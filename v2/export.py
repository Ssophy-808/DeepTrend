"""Generate static, content-addressed end-of-day files from the original DT rules.

No network calls, no user/account data, and no deployment. Manifest is written last,
so a failed build leaves the previous complete preview usable. Run from repo root:
    python -m v2.export --dest .v2-preview
"""
import argparse
import hashlib
import json
import logging
import math
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import app as legacy

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Taipei")
# Explicit public-market field allowlist. Never copy arbitrary CSV columns or private holdings.
CURRENT = ("股票代號 股票名稱 資產類型 資料日期 籌碼資料日期 收盤價 5日線 10日線 20日線 成交量 5日均量 20日高點 20日低點 量價異常 籌碼1日 籌碼3日 籌碼5日 籌碼10日 外資1日 外資3日 外資5日 外資10日 投信1日 投信3日 投信5日 投信10日 自營商1日 自營商3日 自營商5日 自營商10日 技術分數 DeepTrend分數 技術面分數 籌碼分數 量價分數 前次分數 前次資料日期 分數變化 分數變化率 狀態 綜合判斷 技術面 籌碼面 AI評語 進場觀察分數 進場判讀 進場理由 ETF布局判讀 今日漲跌幅 乖離率 均線型態 突破警報 雷達來源 雷達推薦分數 候選分數 候選理由").split()+["Entry Score","ETF Value Score","Trend Score"]
RADAR = ["股票代號","股票名稱","資產類型","資料日期","籌碼資料日期","收盤價","DeepTrend分數","分數變化","Entry Score","ETF Value Score","ETF布局判讀","進場判讀","狀態","雷達來源","雷達推薦分數","候選分數","今日漲跌幅","乖離率","技術分數"]
HISTORY = ["snapshot_date"] + CURRENT + ["狀態程度","買賣訊號"]
CHIP = ["date","ticker","stock_name","source"] + [f"{p}_{s}" for p in ["foreign","foreign_dealer","investment","dealer","dealer_self","dealer_hedge"] for s in ["buy","sell","net"]] + ["total_net"]
FACTOR = ["event_date","stock_id","stock_name","lead_factor","event_type","factor_before","factor_after","factor_change","deeptrend_before","deeptrend_after","close_at_event","price_drop_after","lead_days"] + [f"{key}_{day}d" for day in [1,3,5,10] for key in ["close","return"]]
ENTRY = ["snapshot_date","股票代號","DeepTrend分數","Entry Score","Entry區間","事件類型","收盤價"] + [f"{i}日後報酬率" for i in [1,3,5,10,20]]

def records(df, columns=None):
    if df.empty: return []
    if columns is not None: df = df[[c for c in columns if c in df.columns]]
    # Pandas handles datetime / nan / Inf and NumPy numeric types in valid JSON.
    return json.loads(df.to_json(orient="records", date_format="iso", force_ascii=False, double_precision=12))

def clean(obj):
    if isinstance(obj,pd.DataFrame): return records(obj)
    if isinstance(obj,dict): return {str(k):clean(v) for k,v in obj.items()}
    if isinstance(obj,(list,tuple)): return [clean(v) for v in obj]
    if isinstance(obj,(pd.Timestamp,datetime)): return obj.isoformat()
    if obj is pd.NA or obj is None: return None
    if hasattr(obj,"item"): return clean(obj.item())
    if isinstance(obj,float) and not math.isfinite(obj): return None
    return obj

def payload(obj):
    return json.dumps(clean(obj), ensure_ascii=False, allow_nan=False, separators=(",",":"),sort_keys=True).encode()

def atomic_write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".tmp-")
    try:
        with os.fdopen(fd,"wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

def read_manifest(dest):
    p=dest/"data/manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}

def put(dest,obj):
    data=payload(obj); digest=hashlib.sha256(data).hexdigest()
    rel=f"data/objects/{digest}.json"; path=dest/rel
    if not path.exists(): atomic_write(path,data)
    return rel

def effective_date(df):
    dates=pd.to_datetime(df["資料日期"],errors="coerce").dropna()
    if dates.empty: raise ValueError("No market dates in analysis")
    return dates.max().date().isoformat()

def partition(df, column):
    if df.empty or column not in df: return {}
    return {str(code):x.copy() for code,x in df.groupby(df[column].map(legacy.stock_code_key),sort=False)}

def load_current(path):
    raw=pd.read_excel(path)
    mandatory={"股票代號","股票名稱","DeepTrend分數","Entry Score","資料日期","籌碼資料日期"}
    if raw.empty or not mandatory.issubset(raw): raise ValueError(f"Invalid latest result: {path.name}")
    # Preserve legacy duplicate rows for score/temperature parity; expose them in health.
    # Detail index intentionally uses one record per exact ticker.
    if pd.to_numeric(raw["DeepTrend分數"],errors="coerce").isna().any(): raise ValueError("Missing DT score")
    return legacy.prepare_stock_data(raw)

def enrich_close_change(df, all_kline):
    # Only when we have actual official prior close and matching market date.
    df=df.copy()
    for i,row in df.iterrows():
        rows=all_kline.get(legacy.stock_code_key(row["股票代號"]),[])
        if len(rows)<2 or rows[-1]["date"]!=row["資料日期"]: continue
        prev=rows[-2]["Close"]; close=rows[-1]["Close"]
        if prev and abs(close-row["收盤價"])<0.011:
            df.at[i,"今日漲跌幅"]=round((close-prev)/prev*100,2)
    return df

def kline_records(raw):
    if raw.empty: return []
    k=legacy.official_history_to_kline(raw)
    if k.empty: return []
    close=k["Close"]
    for n in [5,10,20]: k[f"MA{n}"]=close.rolling(n).mean()
    delta=close.diff()
    k["RSI"]=100-100/(1+delta.clip(lower=0).rolling(14).mean()/(-delta.clip(upper=0)).rolling(14).mean())
    # Use the full available series, without inventing opening prices.
    k=k.reset_index().rename(columns={"Date":"date"}); k["date"]=k["date"].dt.strftime("%Y-%m-%d")
    return records(k,["date","Open","High","Low","Close","Volume","MA5","MA10","MA20","RSI"])

def check_previous(dest,latest):
    old=read_manifest(dest)
    if old.get("trading_date","")>latest: raise ValueError("Refusing to replace a newer successful snapshot")
    return old

def export(dest, source=ROOT, kline_dir=None):
    dest=Path(dest).resolve()
    source=Path(source).resolve()
    # The user may have personal account files elsewhere. Only these fixed inputs are accessed.
    legacy.RESULT_FILE=source/"output/stock_analysis_result.xlsx"
    legacy.UNIVERSE_RESULT_FILE=source/"output/universe_analysis_result.xlsx"
    legacy.STOCK_ANALYSIS_HISTORY_FILE=source/"output/stock_analysis_history.csv"
    legacy.CHIP_DAILY_FILE=source/"output/chip_daily.csv"
    legacy.FACTOR_LEAD_HISTORY_FILE=source/"output/factor_lead_history.csv"
    legacy.GROUP_FILE=source/"groups.csv"
    legacy.GROUP_HEAT_HISTORY_FILE=source/"output/group_heat_history.csv"
    w=load_current(legacy.RESULT_FILE); u=load_current(legacy.UNIVERSE_RESULT_FILE)
    latest=effective_date(w); universe_latest=effective_date(u)
    watch_expected=len(pd.read_csv(source/"watchlist.csv")); universe_expected=len(pd.read_csv(source/"universe.csv"))
    if len(w)<math.ceil(watch_expected*.8) or len(u)<math.ceil(universe_expected*.8):
        raise ValueError("Incomplete analysis; keep previous snapshot")
    if latest!=universe_latest: raise ValueError("Pool date mismatch; keep previous snapshot")
    previous=check_previous(dest,latest)
    expected_chip_date=latest
    # Bypass Streamlit wrappers: load each history only once in the offline exporter.
    hist=legacy.load_score_history_data.__wrapped__()
    chip=legacy.load_chip_daily_data.__wrapped__()
    factor=legacy.load_factor_lead_history.__wrapped__()
    groups=legacy.load_group_data.__wrapped__()
    if hist.empty or chip.empty or factor.empty: raise ValueError("Missing historical input; keep previous snapshot")
    chip_date=chip.date.max().date().isoformat()
    if chip_date<expected_chip_date: raise ValueError("Chip data not ready for latest trading day")
    if hist.snapshot_date.max().date().isoformat()<latest: raise ValueError("Score history not ready")
    # Restrict exported detail universe to tracked market stocks. No account, quantity, cost or holdings.
    hp=partition(hist,"股票代號"); cp=partition(chip,"ticker"); fp=partition(factor,"stock_id")
    all_kline={}
    if kline_dir:
        for code in set(w["股票代號"].map(legacy.stock_code_key))|set(u["股票代號"].map(legacy.stock_code_key)):
            if re.fullmatch(r"[0-9A-Za-z]+",code):
                path=Path(kline_dir)/f"{code}.csv"
                if path.exists(): all_kline[code]=kline_records(pd.read_csv(path))
    w=enrich_close_change(w,all_kline); u=enrich_close_change(u,all_kline)
    # Reuse the legacy app algorithms, with already-read data instead of repeated disk/cache copies.
    original={k:getattr(legacy,k) for k in ["load_universe_result","load_group_data","load_score_history_data","load_factor_lead_history"]}
    legacy.load_universe_result=lambda:u.copy()
    legacy.load_group_data=lambda:groups
    try:
        radar=legacy.add_market_candidates_to_stock_df(w,limit=3)
        radar["雷達推薦分數"]=radar.apply(legacy.calculate_radar_priority,axis=1)
        radar=radar.sort_values(["Trend Score","分數變化"],ascending=False,na_position="last")
        candidates=legacy.build_deeptrend_candidate_df(u,limit=10)
        wt,ws,wg=legacy.build_fast_market_temperature_from_result(w,save_group_history=False)
        ut,us,ug=legacy.build_fast_market_temperature_from_result(u,save_group_history=False)
        sync=legacy.calculate_pool_sync(ws,us)
        def temp(stats,snapshot,rank):
            return {"stats":stats,"groups":records(rank),"ratios":legacy.temperature_ratio_vector(snapshot).to_dict(),
                    "advice":legacy.attack_temperature_advice(stats["攻擊溫度分數"]),
                    "change_available":int(snapshot["今日漲跌幅"].notna().sum()),"legacy_high60_available":False}
        forward=legacy.prepare_score_validation_forward_returns(hist)
        intervals=legacy.build_score_interval_validation(hist,event_mode=True)
        tracked=[]
        # Exact same tracker, but only pass each stock's own data (no O(n²) full table scans).
        for ticker,df in forward.groupby("股票代號",sort=False):
            signals=df[df["DeepTrend分數"].ge(60)]
            if not signals.empty:
                tracked.append(legacy.build_signal_tracking(df,signals.tail(21)))
        tracked=[t for t in tracked if not t.empty]
        tracking=pd.concat(tracked,ignore_index=True).sort_values(["觸發日","DeepTrend分數"],ascending=False).head(30) if tracked else pd.DataFrame()
        index={}
        combined=pd.concat([radar,u],ignore_index=True).drop_duplicates("股票代號",keep="first")
        previous_stocks=(json.loads((dest/previous["stock_index"]).read_text()) if previous.get("stock_index") else previous.get("stocks",{}))
        # Cache unchanged stock partitions, including old data and rules revision.
        rules=hashlib.sha256((ROOT/"app.py").read_bytes()+(ROOT/"v2/export.py").read_bytes()).hexdigest()
        for _,row in combined.iterrows():
            ticker=str(row["股票代號"]); code=legacy.stock_code_key(ticker)
            h=hp.get(code,pd.DataFrame()); c=cp.get(code,pd.DataFrame()); f=fp.get(code,pd.DataFrame())
            current=records(pd.DataFrame([row]),CURRENT)[0]
            k=all_kline.get(code,[])
            fingerprint=hashlib.sha256(payload([rules,current,records(h,HISTORY),records(c,CHIP),records(f,FACTOR),k])).hexdigest()
            old=previous_stocks.get(ticker,{})
            if old.get("fingerprint")==fingerprint and all((dest/path).is_file() for path in old.get("files",{}).values()):
                index[ticker]=old; continue
            legacy.load_score_history_data=lambda h=h:h
            legacy.load_factor_lead_history=lambda f=f:f
            score=legacy.prepare_single_stock_score_history(h,code)
            d=legacy.diagnosis_history_stats(ticker)
            d.pop("history",None)
            warning=legacy.diagnosis_warning_factor(ticker)
            entry=legacy.prepare_entry_score_backtest_rows(ticker)
            fsummary=legacy.summarize_factor_lead_history(f)
            # Historical official K is not part of legacy snapshots. Explicit fallback only.
            chart={"mode":"ohlc","rows":k} if k else {"mode":"close_only","rows":records(score,["snapshot_date","收盤價","5日線","10日線","20日線","成交量"])}
            files={
                "overview":put(dest,{"current":current,"diagnosis":d,"warning":warning,"interval":legacy.deeptrend_bucket_info(row["DeepTrend分數"])[:2]}),
                "history":put(dest,records(score,HISTORY)),
                "chip":put(dest,records(c,CHIP)),
                "factor":put(dest,{"summary":records(fsummary),"events":records(f,FACTOR)}),
                "entry":put(dest,{"summary":records(legacy.summarize_entry_score_events(entry)),"groups":records(legacy.summarize_entry_score_groups(entry)),"events":records(entry,ENTRY)}),
                "kline":put(dest,chart),
            }
            index[ticker]={"name":str(row["股票名稱"]),"fingerprint":fingerprint,"files":files}
        health={"watchlist_expected":watch_expected,"watchlist_rows":len(w),"universe_expected":universe_expected,"universe_rows":len(u),
                "watchlist_stale":records(w[w["資料日期"].ne(latest)],RADAR),"universe_stale":records(u[u["資料日期"].ne(latest)],RADAR),
                "chip_date":chip_date,"score_history_rows":len(hist),"chip_rows":len(chip),"factor_rows":len(factor),
                "kline_stocks":len(all_kline),
                "universe_duplicate_rows":int(u["股票代號"].map(legacy.stock_code_key).duplicated().sum()),
                "watchlist_duplicate_rows":int(w["股票代號"].map(legacy.stock_code_key).duplicated().sum())}
        manifest={"schema":2,"trading_date":latest,"last_success":datetime.now(TZ).isoformat(),"mode":"end_of_day","health":health,
                  "radar":put(dest,records(radar,RADAR)),"market":put(dest,records(u,RADAR)),"candidates":put(dest,records(candidates,CURRENT)),
                  "temperature":put(dest,{"observation":temp(wt,ws,wg),"market":temp(ut,us,ug),"sync":sync,"sync_label":legacy.sync_level(sync)}),
                  "validation":put(dest,{"intervals":records(intervals),"tracking":records(tracking),"threshold":60}),"stock_index":put(dest,index),"stock_count":len(index)}
        # Root shell is static; no external CDN, API or third-party browser dependency.
        for file in (ROOT/"v2/web").iterdir():
            if file.is_file(): atomic_write(dest/file.name,file.read_bytes())
        atomic_write(dest/"data/manifest.json",payload(manifest))
        print(f"Exported {len(radar)} radar entries, {len(index)} stocks; date {latest}; preview only.")
        return manifest
    finally:
        for key,value in original.items(): setattr(legacy,key,value)

if __name__=="__main__":
    logging.getLogger("streamlit").setLevel(logging.ERROR)
    p=argparse.ArgumentParser(); p.add_argument("--dest",type=Path,default=ROOT/".v2-preview"); p.add_argument("--source",type=Path,default=ROOT); p.add_argument("--kline-dir",type=Path)
    a=p.parse_args(); export(a.dest,a.source,a.kline_dir)

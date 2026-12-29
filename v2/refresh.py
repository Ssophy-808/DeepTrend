"""Opt-in private post-close runner. Never deploys or pushes. Uses legacy formulas.
Run on a test branch; keep --dest and --cache out of the public repository.
"""
import argparse
import json
import hashlib
import os
import tempfile
import shutil
import time
from datetime import datetime,date
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd

from v2.export import ROOT, export, atomic_write
import main
import update_chip
import update_history
import update_factor_lead_history as factor
from v2.incremental import update_factor_events

TZ=ZoneInfo("Asia/Taipei")

def cache_read(path,max_age):
    try:
        if time.time()-path.stat().st_mtime<=max_age: return json.loads(path.read_text())
    except (OSError,ValueError): pass
    return None

def cache_write(path,obj):
    atomic_write(path,json.dumps(obj,ensure_ascii=False,default=str).encode())

class CachedOfficialHistory:
    """Cache successful closed-month response rows, refresh current month every run.
    Never cache an empty month/failure; reuse identical ticker history in both pools.
    """
    def __init__(self,cache,today,kline_dir):
        self.cache=Path(cache); self.today=today; self.kline_dir=Path(kline_dir)
        self.memo={}
        self.fetchers={"TW":main.fetch_twse_history,"TWO":main.fetch_tpex_history}
    def fetch(self,market,code):
        rows=[]
        for month in main.recent_month_starts():
            key=self.cache/"ohlc"/market/code/(month+".json")
            # Recently closed and older months can be corrected by the exchange: expire weekly.
            current=month[:6]==self.today.strftime("%Y%m")
            cached=None if current else cache_read(key,7*86400)
            if cached is not None:
                data=[{**r,"日期":date.fromisoformat(r["日期"])} for r in cached]
            else:
                data=self.fetchers[market](code,month_starts=[month])
                if data and not current: cache_write(key,data)
            rows.extend(data)
        return rows
    def __call__(self,ticker):
        text=str(ticker).strip(); code=text.split(".")[0]
        if not code.isalnum(): return text,pd.DataFrame()
        if text in self.memo:
            t,h=self.memo[text]; return t,h.copy()
        markets=["TWO","TW"] if text.endswith(".TWO") else ["TW","TWO"]
        result=(text,pd.DataFrame())
        for market in markets:
            rows=self.fetch(market,code)
            if rows:
                h=pd.DataFrame(rows).dropna(subset=["日期"]).sort_values("日期").drop_duplicates("日期",keep="last").tail(80).reset_index(drop=True)
                result=(f"{code}.{market}",h)
                self.kline_dir.mkdir(parents=True,exist_ok=True)
                h.to_csv(self.kline_dir/f"{code}.csv",index=False)
                break
        if not result[1].empty: self.memo[text]=result
        return result[0],result[1].copy()

def configure_paths(work):
    for module in [main,update_chip,update_history,factor]:
        for name,value in vars(module).copy().items():
            if isinstance(value,Path) and value.is_relative_to(ROOT):
                setattr(module,name,work/value.relative_to(ROOT))

def stage_inputs(source,work):
    (work/"output").mkdir()
    for path in ["watchlist.csv","universe.csv","groups.csv","chip.csv","output/chip_daily.csv","output/stock_analysis_history.csv","output/factor_lead_history.csv","output/stock_analysis_result.xlsx","output/universe_analysis_result.xlsx","output/group_heat_history.csv"]:
        if (source/path).is_file(): shutil.copy2(source/path,work/path)

def chip_latest(work):
    df=pd.read_csv(work/"output/chip_daily.csv",usecols=["date","source"])
    date_str=str(df.date.max())
    sources=set(df.loc[df.date.eq(date_str),"source"].dropna())
    return date_str,sources

def current_state(cache,source):
    pointer=Path(cache)/"state.json"
    if not pointer.exists(): return Path(source),False
    try:
        meta=json.loads(pointer.read_text()); path=Path(cache)/"states"/meta["id"]
        if not path.is_dir(): return Path(source),False
        old=pd.read_excel(path/"output/stock_analysis_result.xlsx")["資料日期"].max()
        base=pd.read_excel(Path(source)/"output/stock_analysis_result.xlsx")["資料日期"].max()
        if str(old)>=str(base):
            return path,meta.get("factor_rules")==hashlib.sha256((ROOT/"update_factor_lead_history.py").read_bytes()).hexdigest()
    except (OSError,ValueError,KeyError): pass
    return Path(source),False

def save_state(work,cache):
    key=datetime.now(TZ).strftime("%Y%m%dT%H%M%S%f")
    state=Path(cache)/"states"/key;state.mkdir(parents=True)
    stage_inputs(work,state)
    cache_write(Path(cache)/"state.json",{"id":key,"factor_rules":hashlib.sha256((ROOT/"update_factor_lead_history.py").read_bytes()).hexdigest()})
    # Retain previous state for recovery; trim older complete states only after pointer update.
    for old in sorted(state.parent.iterdir(),reverse=True)[2:]:
        if old.is_dir():shutil.rmtree(old)

def run(dest,cache,source=ROOT):
    os.environ["TZ"]="Asia/Taipei"
    if hasattr(time,"tzset"): time.tzset()
    now=datetime.now(TZ); today=now.date()
    if today.weekday()>=5 or now.hour<14:
        print("Skip: not a weekday after 14:00 Taipei; previous valid data untouched."); return
    cache=Path(cache).resolve(); dest=Path(dest).resolve()
    with tempfile.TemporaryDirectory(prefix="dt-v2-refresh-") as tmp:
        work=Path(tmp)
        initial,trusted_state=current_state(cache,source)
        stage_inputs(initial,work); configure_paths(work)
        previous_hist=factor.prepare_history() if trusted_state else pd.DataFrame()
        previous_events=pd.read_csv(factor.FACTOR_LEAD_FILE) if trusted_state else pd.DataFrame()
        previous_results={name:pd.read_excel(work/"output"/name) for name in ["stock_analysis_result.xlsx","universe_analysis_result.xlsx"]}
        # Main/Chip use date.today(); match Taipei on Actions via TZ env (workflow sets TZ).
        update_chip.main()
        latest,sources=chip_latest(work)
        if latest!=today.isoformat() or len(sources)<2:
            print("Skip: today's two-market chip files not ready (holiday or feed delayed). Previous valid data untouched."); return
        provider=CachedOfficialHistory(cache,today,work/"kline")
        main.get_official_history=provider
        main.main()
        # Existing batch can retain stale rows. Never publish a whole-market stale day.
        for file,pool in [("stock_analysis_result.xlsx","watchlist.csv"),("universe_analysis_result.xlsx","universe.csv")]:
            d=pd.read_excel(work/"output"/file)
            prior=previous_results[file].drop_duplicates("股票代號").set_index("股票代號")
            # Keep the latest valid close on a per-stock regression; preserve the row's actual date.
            for i,row in d.iterrows():
                ticker=row["股票代號"]
                if ticker in prior.index and str(row["資料日期"])<str(prior.loc[ticker,"資料日期"]):
                    d.loc[i,prior.columns]=prior.loc[ticker]
            d.to_excel(work/"output"/file,index=False)
            expected=len(pd.read_csv(work/pool))
            fresh=d["資料日期"].astype(str).eq(today.isoformat()) & d["籌碼資料日期"].astype(str).eq(today.isoformat())
            if fresh.sum()<expected*.8: raise RuntimeError(f"Only {fresh.sum()}/{expected} fresh rows: preserve previous preview")
        update_history.main()
        if trusted_state and not previous_hist.empty:
            events=update_factor_events(previous_hist,factor.prepare_history(),previous_events)
            if events.empty: raise RuntimeError("No factor events; previous preview preserved")
            events.to_csv(factor.FACTOR_LEAD_FILE,index=False,encoding="utf-8-sig")
        else:
            factor.main()
        export(dest,work,work/"kline")
        save_state(work,cache)
        print("Private preview refreshed. No git commit, push or deployment.")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--dest",type=Path,default=ROOT/".v2-preview"); p.add_argument("--cache",type=Path,default=ROOT/".v2-cache"); p.add_argument("--source",type=Path,default=ROOT)
    a=p.parse_args(); run(a.dest,a.cache,a.source)

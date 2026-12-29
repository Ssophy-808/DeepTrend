"""Parity checks for a close-only export against original DT business functions."""
import argparse
import json
import math
from pathlib import Path
import logging
import pandas as pd
import app as old
from v2.export import ROOT, records, clean, RADAR, CURRENT, HISTORY, CHIP, FACTOR, ENTRY, export, read_manifest

def eq(a,b,path=""):
    if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
        assert len(a)==len(b),(path,len(a),len(b))
        for i,(x,y) in enumerate(zip(a,b)): eq(x,y,f"{path}[{i}]")
    elif isinstance(a,dict) and isinstance(b,dict):
        assert set(a)==set(b),(path,set(a)^set(b))
        for k in a: eq(a[k],b[k],path+"."+k)
    elif isinstance(a,(float,int)) and isinstance(b,(float,int)):
        assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8),(path,a,b)
    else: assert a==b,(path,a,b)

def verify(dest):
    dest=Path(dest); m=read_manifest(dest)
    assert m["schema"]==2
    def get(path): return json.loads((dest/path).read_text())
    w=old.prepare_stock_data(pd.read_excel(old.RESULT_FILE))
    u=old.prepare_stock_data(pd.read_excel(old.UNIVERSE_RESULT_FILE))
    r=old.add_market_candidates_to_stock_df(w,limit=3)
    r["雷達推薦分數"]=r.apply(old.calculate_radar_priority,axis=1)
    r=r.sort_values(["Trend Score","分數變化"],ascending=False,na_position="last")
    eq(records(r,RADAR),get(m["radar"]),"radar all rows")
    eq(records(u,RADAR),get(m["market"]),"market all rows")
    eq(records(old.build_deeptrend_candidate_df(u,limit=10),CURRENT),get(m["candidates"]),"candidates")
    idx=get(m["stock_index"])
    combined=pd.concat([r,u],ignore_index=True).drop_duplicates("股票代號",keep="first")
    assert len(idx)==len(combined)
    for _,row in combined.iterrows():
        ticker=str(row["股票代號"])
        eq(records(pd.DataFrame([row]),CURRENT)[0],get(idx[ticker]["files"]["overview"])["current"],ticker+" current")
    h=old.load_score_history_data.__wrapped__()
    c=old.load_chip_daily_data.__wrapped__()
    f=old.load_factor_lead_history.__wrapped__()
    original={k:getattr(old,k) for k in ("load_score_history_data","load_factor_lead_history")}
    old.load_score_history_data=lambda:h
    old.load_factor_lead_history=lambda:f
    try:
        # Across all stocks, verify saved historical date, score, signal marker and institutional rows.
        hp={k:g for k,g in h.groupby("stock_code")};cp={k:g for k,g in c.groupby("stock_code")};fp={k:g for k,g in f.groupby(f.stock_id.map(old.stock_code_key))}
        for ticker,info in idx.items():
            code=old.stock_code_key(ticker); paths=info["files"]
            score=old.prepare_single_stock_score_history(hp.get(code,pd.DataFrame()),code)
            eq(records(score,HISTORY),get(paths["history"]),ticker+" score history")
            eq(records(cp.get(code,pd.DataFrame()),CHIP),get(paths["chip"]),ticker+" chip")
            fx=fp.get(code,pd.DataFrame())
            eq(records(fx,FACTOR),get(paths["factor"])["events"],ticker+" factor events")
            eq(records(old.summarize_factor_lead_history(fx)),get(paths["factor"])["summary"],ticker+" factor summary")
            k=get(paths["kline"]); assert k["mode"]=="close_only" and all("Open" not in v for v in k["rows"])
        # Compare full costly functions with normal global loaders on representative stocks.
        for ticker in list(dict.fromkeys([r.iloc[0]["股票代號"],"2330.TW","0050.TW","2409.TW","3260.TWO"])):
            if ticker not in idx: continue
            paths=idx[ticker]["files"]
            d=old.diagnosis_history_stats(ticker);d.pop("history",None)
            eq(clean(d),get(paths["overview"])["diagnosis"],ticker+" diagnosis")
            eq(clean(old.diagnosis_warning_factor(ticker)),get(paths["overview"])["warning"],ticker+" warning")
            entry=old.prepare_entry_score_backtest_rows(ticker)
            x=get(paths["entry"])
            eq(records(entry,ENTRY),x["events"],ticker+" entry events")
            eq(records(old.summarize_entry_score_events(entry)),x["summary"],ticker+" entry summary")
            eq(records(old.summarize_entry_score_groups(entry)),x["groups"],ticker+" entry groups")
        t=get(m["temperature"])
        a,sa,ga=old.build_fast_market_temperature_from_result(w,False)
        b,sb,gb=old.build_fast_market_temperature_from_result(u,False)
        eq(clean(a),t["observation"]["stats"],"observation temperature")
        eq(clean(b),t["market"]["stats"],"market temperature")
        eq(records(ga),t["observation"]["groups"],"observation groups")
        eq(records(gb),t["market"]["groups"],"market groups")
        eq(clean(old.calculate_pool_sync(sa,sb)),t["sync"],"pool sync")
        v=get(m["validation"])
        eq(records(old.build_score_interval_validation(h,event_mode=True)),v["intervals"],"interval events")
        # Tracking original implementation on exactly its recent eligible rows.
        fw=old.prepare_score_validation_forward_returns(h)
        recent=fw.groupby("股票代號",sort=False).tail(21)
        recent=recent[recent["DeepTrend分數"].ge(60)]
        eq(records(old.build_signal_tracking(fw,recent)),v["tracking"],"signal tracking")
    finally:
        for key,val in original.items(): setattr(old,key,val)
    print(f"PASS: {len(r)} radar rows, {len(u)} market rows, {len(idx)} unique details; all score/signal/chip/factor rows, representative Entry/diagnosis, both temperatures, interval events and tracking.")
if __name__=="__main__":
    logging.getLogger("streamlit").setLevel(logging.ERROR)
    p=argparse.ArgumentParser();p.add_argument("--dest",type=Path,default=ROOT/".v2-preview");a=p.parse_args();verify(a.dest)

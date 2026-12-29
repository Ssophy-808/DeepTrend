"""Preserve legacy factor-event rules; recompute only the affected event tail."""
import pandas as pd
from update_factor_lead_history import detect_factor_events, FORWARD_DAYS

FIELDS=["snapshot_date","股票代號","股票名稱","收盤價","DeepTrend分數","技術面分數","籌碼分數","量價分數"]

def update_factor_events(previous_history,new_history,previous_events):
    """Inputs must be normalized by legacy prepare_history(). Existing events
    must correspond to previous_history and same factor rules. A modified row
    can change events up to max(FORWARD_DAYS) earlier, plus one lookbehind.
    """
    old={k:g.reset_index(drop=True) for k,g in previous_history.groupby("股票代號")}
    existing={k:g.copy() for k,g in previous_events.groupby("stock_id")} if "stock_id" in previous_events else {}
    pieces=[]
    for ticker,rows in new_history.groupby("股票代號"):
        rows=rows.reset_index(drop=True)
        prev=old.get(ticker,pd.DataFrame())
        before=existing.get(ticker,pd.DataFrame())
        if prev.empty:
            result=detect_factor_events(rows)
        else:
            n=min(len(prev),len(rows));a=prev[FIELDS].iloc[:n];b=rows[FIELDS].iloc[:n]
            identical=(a.eq(b)|(a.isna()&b.isna())).all(axis=1)
            differences=identical.index[~identical].tolist()
            changed=differences[0] if differences else n
            if changed==len(prev)==len(rows):
                result=before
            else:
                start=max(0,changed-max(FORWARD_DAYS))
                cutoff=rows.iloc[start]["snapshot_date"].date().isoformat() if start<len(rows) else "9999-12-31"
                untouched=before[before["event_date"].astype(str)<cutoff] if not before.empty else before
                tail=detect_factor_events(rows.iloc[max(0,start-1):])
                if not tail.empty: tail=tail[tail["event_date"].astype(str)>=cutoff]
                result=pd.concat([untouched,tail],ignore_index=True)
        if not result.empty: pieces.append(result)
    if not pieces:return pd.DataFrame()
    return pd.concat(pieces,ignore_index=True).sort_values(["event_date","stock_id","lead_factor"]).reset_index(drop=True)

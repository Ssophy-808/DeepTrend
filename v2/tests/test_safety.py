import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from v2.export import atomic_write, put, check_previous, export, ROOT, read_manifest, kline_records
from v2.refresh import CachedOfficialHistory
import main

class SafetyTests(unittest.TestCase):
    def test_atomic_failure_keeps_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); m=d/"data/manifest.json"
            atomic_write(m,b'{"trading_date":"2026-12-28","schema":2}')
            previous=m.read_bytes()
            with self.assertRaises(ValueError):check_previous(d,"2026-12-27")
            with self.assertRaises(FileNotFoundError):export(d,d/"not-existing")
            self.assertEqual(previous,m.read_bytes())
    def test_content_addressing(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); a=put(d,{"b":pd.NA,"a":1})
            b=put(d,{"a":1,"b":None})
            self.assertEqual(a,b)
            self.assertEqual(json.loads((d/a).read_text()),{"a":1,"b":None})
    def test_cache_months_and_same_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); calls=[]
            def fake(code,month_starts):
                m=month_starts[0]; calls.append((code,m))
                return [{"日期":date(int(m[:4]),int(m[4:6]),5),"開盤價":10,"收盤價":11,"最高價":12,"最低價":9,"成交量":100}]
            with patch.object(main,"recent_month_starts",return_value=["20261201","20261101"]),patch.object(main,"fetch_twse_history",side_effect=fake):
                a=CachedOfficialHistory(d/"cache",date(2026,12,29),d/"kline")
                ticker,first=a("2330.TW");_,second=a("2330.TW")
                pd.testing.assert_frame_equal(first,second)
                self.assertEqual(len(calls),2)
                b=CachedOfficialHistory(d/"cache",date(2026,12,29),d/"kline")
                _,third=b("2330.TW");pd.testing.assert_frame_equal(first,third)
                self.assertEqual(calls,[("2330","20261201"),("2330","20261101"),("2330","20261201")])
                self.assertEqual(len(kline_records(third)),2)
if __name__=="__main__":unittest.main()

class IncrementalTests(unittest.TestCase):
    def test_tail_changes_match_full_replay(self):
        from v2.incremental import update_factor_events
        from update_factor_lead_history import detect_factor_events
        rows=[]
        for ticker in ["2330.TW","0050.TW"]:
            for i,d in enumerate(pd.bdate_range("2026-10-01",periods=40)):
                rows.append({"股票代號":ticker,"股票名稱":"測試","snapshot_date":d,"收盤價":100-i*.8,"DeepTrend分數":60 if i%2 else 20,"技術面分數":80 if i%2 else 20,"籌碼分數":40 if i%2 else -10,"量價分數":40 if i%2 else 0})
        h=pd.DataFrame(rows);before=h.groupby("股票代號").head(35)
        original=detect_factor_events(before)
        for new in [h,h.assign(收盤價=lambda d:d["收盤價"].where(d.index!=17,110)),h.groupby("股票代號").head(34)]:
            expect=detect_factor_events(new)
            actual=update_factor_events(before,new,original)
            pd.testing.assert_frame_equal(actual,expect,check_dtype=False)

import sys, time, statistics, json, types, warnings, logging
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
logging.getLogger("streamlit").setLevel(logging.ERROR)
import main, update_factor_lead_history as factor
app=types.ModuleType('app_baseline')
app.__file__=str(ROOT/'app.py')
sys.modules[app.__name__]=app
src=(ROOT/'app.py').read_text().split('# Keep the original Streamlit entry point;')[0].split('st.set_page_config(page_title="DeepTrend"')[0]
exec(compile(src,app.__file__,'exec'),app.__dict__)
def bench(label, fn, n=3):
 times=[]
 for _ in range(n):
  t=time.perf_counter(); d=fn(); times.append(time.perf_counter()-t)
 print(f'{label}: median={statistics.median(times):.3f}s; samples={[round(i,3) for i in times]}',flush=True)
 return d
w=bench('watchlist Excel',app.load_stock_result)
u=bench('universe Excel',lambda:pd.read_excel(app.UNIVERSE_RESULT_FILE))
h=bench('history raw CSV',lambda:pd.read_csv(app.STOCK_ANALYSIS_HISTORY_FILE))
c=bench('chip raw CSV',lambda:pd.read_csv(app.CHIP_DAILY_FILE))
f=bench('factor raw CSV',lambda:pd.read_csv(app.FACTOR_LEAD_HISTORY_FILE))
def cold(func):
 func.clear();return func()
hist=bench('history cleaned (cold cached function)',lambda:cold(app.load_score_history_data))
chip=bench('chip cleaned (cold cached function)',lambda:cold(app.load_chip_daily_data))
bench('history second independent loader',lambda:cold(app.load_stock_analysis_history))
bench('factor cleaned (cold cache)',lambda:cold(app.load_factor_lead_history))
bench('chip ticker/date query in memory',lambda:chip[(chip.stock_code=='2330') & (chip.date>=pd.Timestamp('2026-11-01'))])
bench('stock score history query+labels',lambda:app.prepare_single_stock_score_history(hist,'2330'))
p=bench('prepare watchlist',lambda:app.prepare_stock_data(w.copy()))
q=bench('prepare market pool',lambda:app.prepare_stock_data(u.copy()))
bench('candidate + radar ranking',lambda:app.add_market_candidates_to_stock_df(p).apply(app.calculate_radar_priority,axis=1))
bench('market temperature',lambda:app.build_fast_market_temperature_from_result(q))
bench('DT event validation',lambda:app.build_score_interval_validation(hist,event_mode=True))
bench('factor events full replay',lambda:factor.detect_factor_events(factor.prepare_history()))
def score_only():
 for _,r in pd.concat([w,u]).iterrows():
  a=main.score_technical(r['收盤價'],r['5日線'],r['10日線'],r['20日線'],r['5日線'],r['20日線'],r['成交量'],r['5日均量'],r['20日高點'],r['20日低點'])
  b=main.score_chip(r['籌碼1日'],r['籌碼3日'],r['籌碼5日'],r['籌碼10日'],r['外資5日'],r['投信5日'])
  main.detect_volume_price_signal(r['收盤價'],r['收盤價'],r['成交量'],r['5日均量'],r['20日高點'])
  main.score_entry_position(r['收盤價'],r['5日線'],r['10日線'],r['20日線'],r['成交量'],r['5日均量'],r['20日高點'],r['20日低點'],r['DeepTrend分數'],r['分數變化'])
bench('634 rows score functions (saved inputs, missing prior MA/close approximated; timing only)',score_only)
# Existing app actual runner, externally blocked/no network: isolate pure page cost, not live timing.
from streamlit.testing.v1 import AppTest
from unittest.mock import patch
class Offline:
 def json(self): return {}
with patch('requests.get',return_value=Offline()):
 bench('Streamlit radar script execution, offline (AppTest, no browser/network)',lambda:AppTest.from_file(str(ROOT/'app.py'),default_timeout=90).run(),2)

"""Optional browser smoke test. Serve preview locally first.
pip install playwright; playwright install chromium
python -m v2.mobile_check [--chromium /path/to/chromium]
"""
import argparse
import statistics
import time
from playwright.sync_api import sync_playwright

def test(url,chromium=None):
    with sync_playwright() as p:
        kwargs={"headless":True}
        if chromium:kwargs["executable_path"]=chromium
        b=p.chromium.launch(**kwargs)
        elapsed=[]
        for i in range(3):
            ctx=b.new_context(viewport={"width":390,"height":844},is_mobile=True,device_scale_factor=2,has_touch=True)
            page=ctx.new_page();errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            t=time.perf_counter();page.goto(url,timeout=60000);page.locator(".stock-card").first.wait_for(timeout=60000)
            elapsed.append(time.perf_counter()-t)
            assert page.locator(".stock-card").count()==20
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if i==0:
                page.locator(".stock-card").first.click()
                page.locator(".metric-grid").first.wait_for()
                for tab,heading in [("K線","日 K 線"),("分數歷史","分數歷史"),("因子分析","因子領先分析"),("籌碼查帳","籌碼查帳"),("Entry 驗證","Entry 區間事件"),("完整資料","完整分析資料")]:
                    page.get_by_role("button",name=tab,exact=True).click();page.get_by_role("heading",name=heading,exact=True).wait_for()
                for name in ["市場溫度","事件驗證","資料健康"]:
                    page.locator("#nav").get_by_role("button",name=name,exact=True).click();page.get_by_role("heading",name=name,exact=True).wait_for()
            assert not errors,errors
            ctx.close()
        b.close()
    print("Mobile emulation, first usable card:",[round(x,3) for x in elapsed],"median",round(statistics.median(elapsed),3),"seconds")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--url",default="http://127.0.0.1:8766/");p.add_argument("--chromium");args=p.parse_args();test(args.url,args.chromium)

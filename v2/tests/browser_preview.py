"""Isolated browser QA of every preview view at five viewport sizes."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--assets',type=Path,default=ROOT/'.v2-preview')
parser.add_argument('--output',type=Path)
parser.add_argument('--browser',choices=['chromium','firefox','webkit'],default='chromium')
args=parser.parse_args()
RESULTS=(args.output or ROOT/'.v2-preview'/('browser-qa' if args.browser=='chromium' else 'browser-qa-'+args.browser)).resolve()
RESULTS.mkdir(parents=True,exist_ok=True)
BASE='http://127.0.0.1:8766/'
SIZES=[(1280,900),(768,1024),(390,844),(375,812),(320,740)]
TABS=[('總覽','台積電 2330.TW'),('K線','日 K 線'),('分數歷史','分數歷史'),('因子分析','因子領先分析'),('籌碼查帳','籌碼查帳'),('Entry 驗證','Entry 區間事件'),('完整資料','完整分析資料')]
expect.set_options(timeout=30000)
results=[]

def checkpoint(page,width,label,record):
    page.evaluate('document.fonts.ready')
    page.evaluate('window.scrollTo(0,0)')
    page.evaluate('() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
    page.screenshot(path=str(RESULTS/f'{width}-{label}.png'),full_page=True)
    metrics=page.evaluate('''() => ({width:innerWidth,client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,canvas:[...document.querySelectorAll('canvas')].map(c=>({width:c.clientWidth,height:c.clientHeight,pixels:c.width*c.height})),badText:[...document.querySelectorAll('main td,main .metric strong')].filter(x=>/^(NaN|undefined|Infinity)$/.test(x.textContent)).map(x=>x.textContent)})''')
    assert metrics['scroll']<=metrics['width'],(label,metrics)
    assert not metrics['badText'],(label,metrics['badText'])
    assert all(c['pixels']>0 and c['width']>0 for c in metrics['canvas']),label
    record['views'].append({'name':label,'layout':metrics})

def check_tables(page):
    for table in page.locator('table').all():
        first=table.locator('th').first
        if 'identity' in (first.get_attribute('class') or '').split():
            if 'date-identity' in (first.get_attribute('class') or '').split():
                assert first.evaluate('(e)=>getComputedStyle(e).whiteSpace')=='nowrap'
            wrap=table.locator('..')
            wrap.evaluate('(e)=>e.scrollLeft=200')
            cell=table.locator('tbody tr').first.locator('td').first
            if cell.count():
                bounds=cell.bounding_box(); region=wrap.bounding_box()
                assert abs(bounds['x']-region['x'])<3,(bounds,region)
            wrap.evaluate('(e)=>e.scrollLeft=0')

with sync_playwright() as pw:
    browser=getattr(pw,args.browser).launch(headless=True)
    for width,height in SIZES:
        record={'engine':args.browser,'version':browser.version,'mobile_mode':'viewport-only' if args.browser=='firefox' else ('mobile-touch' if width<500 else 'desktop'),'width':width,'height':height,'views':[],'console':[],'errors':[],'requests_failed':[]}
        results.append(record)
        context_options={'viewport':{'width':width,'height':height},'device_scale_factor':1}
        if args.browser!='firefox':context_options.update(is_mobile=width<500,has_touch=width<500)
        ctx=browser.new_context(**context_options)
        page=ctx.new_page()
        # Route only this isolated test origin to the identical preview files.
        # Test file rendering independently of the HTTP server; no external requests are needed.
        from urllib.parse import urlsplit,unquote
        import mimetypes
        assets=args.assets.resolve()
        def local_asset(route):
            relative=unquote(urlsplit(route.request.url).path).lstrip('/') or 'index.html'
            asset=(assets/relative).resolve()
            if not asset.is_relative_to(assets) or not asset.is_file():
                route.fulfill(status=404,body='not found');return
            route.fulfill(path=str(asset),content_type=mimetypes.guess_type(str(asset))[0] or 'application/octet-stream')
        page.route(BASE+'**',local_asset)
        page.on('pageerror',lambda error,r=record:r['errors'].append(str(error)))
        page.on('console',lambda msg,r=record:r['console'].append(msg.text) if msg.type=='error' else None)
        page.on('requestfailed',lambda req,r=record:r['requests_failed'].append(req.url))
        try:
            page.goto(BASE)
            expect(page.locator('.stock-card')).to_have_count(20)
            checkpoint(page,width,'radar',record)
            expect(page.get_by_role('option',name='漲跌幅（未提供）',exact=True)).to_be_disabled()
            page.get_by_role('button',name='下一頁',exact=True).click()
            expect(page.locator('.pager')).to_contain_text('21–40')
            page.get_by_role('textbox',name='搜尋股票').fill('2330')
            expect(page.locator('.stock-card')).to_have_count(1)
            page.get_by_role('textbox',name='搜尋股票').fill('not-a-stock')
            expect(page.get_by_text('找不到股票',exact=True)).to_be_visible()
            page.get_by_role('textbox',name='搜尋股票').fill('2330')
            page.locator('.stock-card').click()
            expect(page.get_by_role('heading',name='台積電 2330.TW',exact=True)).to_be_visible()
            pick=page.get_by_label('股票代號',exact=True)
            pick.fill('999999')
            page.get_by_role('button',name='查看',exact=True).click()
            page.get_by_role('button',name='查看',exact=True).click()
            expect(page.get_by_role('alert')).to_be_visible()
            expect(page.locator('main .panel')).to_have_count(0)
            expect(page.locator('main .warning')).to_have_count(1)
            checkpoint(page,width,'invalid-query',record)
            pick.fill('2330');pick.press('Enter')
            expect(page.get_by_role('heading',name='台積電 2330.TW',exact=True)).to_be_visible()
            for tab,heading in TABS:
                page.get_by_role('button',name=tab,exact=True).click()
                expect(page.get_by_role('heading',name=heading,exact=True)).to_be_visible()
                checkpoint(page,width,{'總覽':'overview','K線':'kline','分數歷史':'history','因子分析':'factor','籌碼查帳':'chip','Entry 驗證':'entry','完整資料':'full'}[tab],record)
                check_tables(page)
                if tab=='因子分析':
                    select=page.get_by_role('combobox',name='領先因子篩選')
                    if select.locator('option').count()>1:
                        value=select.locator('option').nth(1).get_attribute('value') or select.locator('option').nth(1).inner_text()
                        select.select_option(label=value)
                        for row in page.locator('table').last.locator('tbody tr').all():
                            assert row.locator('td').first.inner_text()==value
                if tab=='籌碼查帳':
                    page.get_by_label('開始日期',exact=True).fill('2026-12-29')
                    expect(page.get_by_text('開始日期不可晚於結束日期',exact=True)).to_be_visible()
                    page.get_by_label('開始日期',exact=True).fill('2026-12-25')
                    page.get_by_label('結束日期',exact=True).fill('2026-12-25')
                    expect(page.get_by_text('此日期區間沒有資料',exact=True)).to_be_visible()
                if tab=='Entry 驗證':
                    period=page.get_by_role('combobox',name='觀察期間').first
                    expect(period).to_have_value('5' if width<=760 else 'all')
                    period.select_option('1')
                    expect(page.locator('table').first).to_contain_text('1日上漲率')
                    assert '5日上漲率' not in page.locator('table').first.inner_text()
                    period.select_option('all')
                    table=page.locator('table').first.inner_text()
                    assert table.index('1日上漲率')<table.index('3日上漲率')<table.index('5日上漲率')<table.index('10日上漲率')
            # Selecting another stock after scrolling tabs must reveal the active overview.
            pick.fill('0050');page.get_by_role('button',name='查看',exact=True).click()
            expect(page.get_by_role('heading',name='元大台灣50 0050.TW',exact=True)).to_be_visible()
            active=page.get_by_role('button',name='總覽',exact=True).bounding_box()
            tabs=page.locator('.tabs').bounding_box()
            assert active['x']>=tabs['x']-1 and active['x']+active['width']<=tabs['x']+tabs['width']+1
            checkpoint(page,width,'etf',record)
            for nav,label in [('市場溫度','temperature'),('事件驗證','validation'),('資料健康','health')]:
                page.locator('#nav').get_by_role('button',name=nav,exact=True).click()
                expect(page.get_by_role('heading',name=nav,exact=True)).to_be_visible()
                if nav=='市場溫度':expect(page.get_by_role('heading',name='ETF 分批觀察',exact=True)).to_be_visible()
                checkpoint(page,width,label,record)
                for detail in page.locator('details').all():
                    detail.locator('summary').click()
                    expect(detail).to_have_attribute('open','')
                # Toggle callbacks run asynchronously; wait for the opened tables to exist.
                if page.locator('details').count():
                    expect(page.locator('details').first.locator('table')).to_be_visible()
                    checkpoint(page,width,label+'-expanded',record)
                check_tables(page)
                if nav=='市場溫度':
                    row=page.locator('details').first.get_by_role('row').filter(has=page.get_by_role('cell',name='收盤創60日高',exact=True))
                    expect(row.get_by_role('cell').nth(1)).to_have_text('未提供')
            assert not record['errors'],record['errors']
            assert not record['console'],record['console']
            record['status']='passed'
        except Exception as error:
            record['status']='failed';record['failure']=str(error)
            page.screenshot(path=str(RESULTS/f'{width}-FAIL.png'),full_page=True)
        finally:
            ctx.close()
            (RESULTS/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
            print(width,record['status'],record.get('failure','')[:500],flush=True)
    browser.close()
if any(r['status']!='passed' for r in results):raise SystemExit(1)

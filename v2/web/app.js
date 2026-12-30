"use strict";
const $=id=>document.getElementById(id), main=$("main"), mem=new Map();
const el=(tag,text,cls)=>{let x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x};
const num=(x,d=1)=>x===null||x===undefined||x===""||!Number.isFinite(Number(x))?"—":Number(x).toLocaleString("zh-TW",{maximumFractionDigits:d});
const sign=x=>x===null||x===undefined||x===""||!Number.isFinite(Number(x))?"—":(Number(x)>0?"+":"")+num(x);
const day=x=>String(x??"").slice(0,10), tone=x=>Number(x)>0?"up":Number(x)<0?"down":"neutral";
const fields=(parent,title,value,subtitle)=>{let box=el("div",undefined,"metric");box.append(el("span",title),el("strong",value));if(subtitle)box.append(el("small",subtitle));parent.append(box)};
const title=(name,desc)=>{main.replaceChildren(el("h1",name));if(desc)main.append(el("p",desc,"muted"))};
const panel=(parent,heading)=>{let x=el("section",undefined,"panel");if(heading)x.append(el("h2",heading));parent.append(x);return x};
const warn=(parent,msg)=>parent.append(el("p",msg,"warning"));
const empty=(parent,msg="目前沒有可用資料")=>parent.append(el("p",msg,"empty"));
const hasNumber=x=>x!==null&&x!==undefined&&x!==""&&Number.isFinite(Number(x));
const columnLabels={snapshot_date:"資料日期",date:"日期",event_date:"事件日期",lead_factor:"領先因子",factor_change:"因子分數變化",price_drop_after:"後續下跌",lead_days:"領先天數",stock_id:"股票代號",stock_name:"股票名稱",ticker:"股票代號",source:"資料來源",Open:"開盤價",High:"最高價",Low:"最低價",Close:"收盤價",Volume:"成交量",RSI:"RSI",MA5:"5日線",MA10:"10日線",MA20:"20日線"};
const periodOf=k=>k.match(/^(1|3|5|10|20)日/)?.[1]||k.match(/_(1|3|5|10|20)d$/)?.[1];
const percentColumn=k=>/上漲率|下跌率|平均報酬|報酬率|命中率|事件占比|強勢比例|目前報酬|分數變化率|乖離率|今日漲跌幅/.test(k)||/^return_\d+d$/.test(k);
function columnLabel(k){
 if(columnLabels[k])return columnLabels[k];
 const chip=k.match(/^(foreign_dealer|foreign|investment|dealer_self|dealer_hedge|dealer)_(buy|sell|net)$/);
 if(chip)return ({foreign_dealer:"外資自營商",foreign:"外資",investment:"投信",dealer_self:"自營商自行買賣",dealer_hedge:"自營商避險",dealer:"自營商"}[chip[1]])+({buy:"買進",sell:"賣出",net:"買賣超"}[chip[2]])+"（股）";
 const extra={total_net:"三大法人買賣超（股）",event_type:"事件類型",factor_before:"因子原分數",factor_after:"因子新分數",deeptrend_before:"DT原分數",deeptrend_after:"DT新分數",close_at_event:"事件收盤價"};
 if(extra[k])return extra[k];
 if(/^close_\d+d$/.test(k))return k.match(/\d+/)[0]+"日後收盤價";
 if(/^return_\d+d$/.test(k))return k.match(/\d+/)[0]+"日後報酬（%）";
 if(percentColumn(k))return k+"（%）";
 return k;
}
function cellText(k,v){
 if(v===null||v===undefined||v==="")return "—";
 if(typeof v==="boolean")return v?"是":"否";
 if(/^(date|event_date|snapshot_date)$/.test(k))return day(v);
 return typeof v==="number"?num(v,2)+(percentColumn(k)?"%":""):String(v);
}
function addTable(parent,rows,cols,labels){
 if(!rows?.length){empty(parent);return}
 cols=[...(cols||Object.keys(rows[0]))];
 const chronological=cols.filter(periodOf).sort((a,b)=>Number(periodOf(a))-Number(periodOf(b)));
 let periodIndex=0;cols=cols.map(k=>periodOf(k)?chronological[periodIndex++]:k);
 const identities=["區間","Entry區間","情境","股票名稱","stock_name","領先因子","lead_factor","項目","族群","股票代號","stock_id","ticker","日期","event_date","snapshot_date","觸發日"];
 const key=identities.find(k=>cols.includes(k));
 const identityClass=/^(日期|date|event_date|snapshot_date|觸發日)$/.test(key||"")?"identity date-identity":"identity";
 if(key)cols=[key,...cols.filter(k=>k!==key)];
 const periods=[...new Set(cols.map(periodOf).filter(Boolean))].sort((a,b)=>Number(a)-Number(b));
 let period="all";
 const wrap=el("div",undefined,"table-wrap");
 wrap.tabIndex=0;wrap.setAttribute("role","region");wrap.setAttribute("aria-label","資料表，可左右捲動");
 if(periods.length>1){
  const bar=el("label",undefined,"table-period");bar.append(el("span","觀察期間"));
  const select=el("select");select.setAttribute("aria-label","觀察期間");
  for(const value of ["all",...periods]){const o=el("option",value==="all"?"全部期間":value+"日");o.value=value;select.append(o)}
  period=window.matchMedia("(max-width: 760px)").matches?(periods.includes("5")?"5":periods[0]):"all";
  select.value=period;select.onchange=()=>{period=select.value;draw()};bar.append(select);parent.append(bar);
 }
 function draw(){
  const visible=cols.filter(k=>period==="all"||!periodOf(k)||periodOf(k)===period);
  const table=el("table"),head=el("thead"),tr=el("tr");
  visible.forEach((col,i)=>{const th=el("th",labels?.[col]||columnLabel(col));th.scope="col";if(i===0&&key)th.className=identityClass;tr.append(th)});
  head.append(tr);table.append(head);const body=el("tbody");
  for(const r of rows){const line=el("tr");visible.forEach((col,i)=>{const td=el("td",cellText(col,r[col]));if(i===0&&key)td.className=identityClass;line.append(td)});body.append(line)}
  table.append(body);wrap.replaceChildren(table);
 }
 parent.append(el("small","可左右捲動，首欄固定顯示。","table-hint"),wrap);draw();
}
function details(parent,label,callback){let d=el("details");d.append(el("summary",label));d.addEventListener("toggle",()=>{if(d.open&&!d.dataset.created){d.dataset.created="1";callback(d)}});parent.append(d)}
async function data(path){if(!path||!/^data\/objects\/[a-f0-9]{64}\.json$/.test(path))throw new Error("資料索引無效");if(!mem.has(path)){let p=fetch(path).then(r=>{if(!r.ok)throw Error("讀取資料失敗");return r.json()});mem.set(path,p);p.catch(()=>mem.delete(path))}return mem.get(path)}
let manifest,radar,index,selected,page="radar",request=0,tabRequest=0;
const tabNames={overview:"總覽",kline:"K線",history:"分數歷史",factor:"因子分析",chip:"籌碼查帳",entry:"Entry 驗證",full:"完整資料"};
const stockName=r=>r["股票名稱"]+" "+r["股票代號"];
function card(r){let b=el("button",undefined,"stock-card");b.type="button";b.dataset.stock=r["股票代號"];b.setAttribute("aria-label","查看 "+stockName(r));let top=el("div",undefined,"stock-top"),name=el("div"),tag=r["資料日期"]!==manifest.trading_date?"舊資料":r["雷達來源"]==="市場池潛力股"?"潛力股":r["狀態"]||"";name.append(el("div",r["股票名稱"],"stock-name"),el("small",r["股票代號"]));top.append(name,el("span",tag,"tag"));b.append(top);let scores=el("div",undefined,"score-row");for(let [k,v,c] of [["DT Score",num(r["DeepTrend分數"]),""],["分數變化",sign(r["分數變化"]),tone(r["分數變化"])],[r["資產類型"]==="ETF"?"ETF Value":"Entry",num(r[r["資產類型"]==="ETF"?"ETF Value Score":"Entry Score"]),""]]){let s=el("div");s.append(el("span",k),el("strong",v,c));scores.append(s)}b.append(scores);let foot=el("div",undefined,"card-footer");foot.append(el("span","收盤 "+num(r["收盤價"],2)),el("span",day(r["資料日期"])));b.append(foot);b.onclick=()=>navigate("diagnosis",r["股票代號"]);return b}
function setNav(p){document.querySelectorAll("#nav button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.page===p)))}
async function navigate(p,stock){let token=++request;page=p;setNav(p);if(stock)selected=stock;main.replaceChildren(el("p","讀取資料中…","loading"));try{
 if(p==="radar"){radar=radar||await data(manifest.radar);if(token===request)showRadar()}
 else if(p==="diagnosis"){index=index||await data(manifest.stock_index);if(token===request)showDiagnosis()}
 else if(p==="temperature"){let t=await data(manifest.temperature);if(token===request)await showTemperature(t)}
 else if(p==="validation"){let t=await data(manifest.validation);if(token===request)showValidation(t)}
 else if(p==="health")showHealth()
 }catch(e){if(token===request){title("資料暫時無法讀取");warn(main,e.message+"；請稍後重試。");let b=el("button","重試");b.onclick=()=>navigate(p);main.append(b)}}}
function showRadar(){title("股票雷達","最新盤後資料 · "+radar.length+" 檔");let bar=el("div",undefined,"toolbar"),search=el("input");search.placeholder="搜尋名稱或代號";search.setAttribute("aria-label","搜尋股票");let sort=el("select");sort.setAttribute("aria-label","排序方式");for(let [k,v] of [["DeepTrend分數","DT 分數"],["Entry Score","Entry 分數"],["雷達推薦分數","DT 研究順序"],["分數變化","分數變化"],["技術分數","技術分數"],["今日漲跌幅","漲跌幅"],["乖離率","乖離率"],["收盤價","收盤價"]]){let o=el("option",v);o.value=k;const available=radar.filter(r=>hasNumber(r[k])).length;o.disabled=available===0;if(!available)o.textContent=v+"（未提供）";sort.append(o)}bar.append(search,sort);main.append(bar);let list=el("div",undefined,"cards"),pager=el("div",undefined,"pager");const coverage=el("p",undefined,"muted");main.append(coverage,list,pager);let n=0,size=20;function draw(){let q=search.value.trim().toLowerCase(),rows=radar.filter(r=>stockName(r).toLowerCase().includes(q)),key=sort.value;const available=rows.filter(r=>hasNumber(r[key])).length;coverage.textContent=available<rows.length?"排序欄位有 "+available+" / "+rows.length+" 筆可用，缺值置於最後。":"";rows.sort((a,b)=>(b[key]??-Infinity)-(a[key]??-Infinity)||(b["DeepTrend分數"]??0)-(a["DeepTrend分數"]??0));n=Math.min(n,Math.max(0,Math.ceil(rows.length/size)-1));list.replaceChildren(...rows.slice(n*size,n*size+size).map(card));if(!rows.length)empty(list,"找不到股票");let prev=el("button","上一頁"),next=el("button","下一頁");prev.disabled=n===0;next.disabled=(n+1)*size>=rows.length;prev.onclick=()=>{n--;draw()};next.onclick=()=>{n++;draw()};pager.replaceChildren(prev,el("small",rows.length?((n*size+1)+"–"+Math.min((n+1)*size,rows.length)+" / "+rows.length):"0"),next)}search.oninput=sort.onchange=()=>{n=0;draw()};draw()}
function showDiagnosis(){
 title("股票診斷");
 const bar=el("form",undefined,"toolbar"),pick=el("input"),go=el("button","查看"),dl=el("datalist");
 pick.setAttribute("list","stocks");pick.placeholder="選擇或輸入股票代號";pick.setAttribute("aria-label","股票代號");
 dl.id="stocks";for(const [k,v] of Object.entries(index)){const o=el("option",v.name);o.value=k;dl.append(o)}
 if(!selected||!index[selected])selected=radar?.[0]?.["股票代號"]||Object.keys(index)[0];
 pick.value=selected;go.type="submit";bar.append(pick,dl,go);main.append(bar);
 const error=el("p",undefined,"warning"),tabs=el("div",undefined,"tabs"),body=el("div");
 error.id="stock-error";error.hidden=true;error.setAttribute("role","alert");pick.setAttribute("aria-describedby",error.id);
 tabs.setAttribute("aria-label","股票診斷分頁");main.append(error,el("small","分頁可左右滑動","tab-hint"),tabs,body);
 function invalidate(){
  ++tabRequest;body.replaceChildren();tabs.replaceChildren();
 }
 pick.oninput=()=>{invalidate();error.hidden=true;pick.removeAttribute("aria-invalid")};
 bar.onsubmit=event=>{
  event.preventDefault();
  const key=pick.value.trim(),found=Object.keys(index).find(k=>k.toUpperCase()===key.toUpperCase()||k.split(".")[0]===key||index[k].name===key);
  if(!found){invalidate();error.textContent="查無此股票，請確認代號或名稱後重新查詢。";error.hidden=false;pick.setAttribute("aria-invalid","true");return}
  error.hidden=true;pick.removeAttribute("aria-invalid");selected=found;pick.value=found;drawTabs("overview");
 };
 // WebKit may consume Enter for datalist completion instead of implicit form submit.
 pick.onkeydown=event=>{
  if(event.key==="Enter"&&!event.isComposing&&event.keyCode!==229){
   event.preventDefault();bar.requestSubmit();
  }
 };
 async function drawTabs(name){
  const local=++tabRequest,nav=request,stock=selected;
  tabs.replaceChildren(...Object.entries(tabNames).map(([k,v])=>{const b=el("button",v);b.setAttribute("aria-pressed",String(k===name));b.onclick=()=>drawTabs(k);return b}));
  const active=tabs.querySelector('[aria-pressed="true"]');
  if(active)tabs.scrollLeft=Math.max(0,active.offsetLeft-tabs.offsetLeft-(tabs.clientWidth-active.offsetWidth)/2);
  body.replaceChildren(el("p","載入 "+index[stock].name+"…","loading"));
  try{
   const f=index[stock].files,x=await data(f[name==="full"?"overview":name]);
   if(local!==tabRequest||nav!==request)return;
   body.replaceChildren();
   if(name==="overview")overview(body,x);else if(name==="full")full(body,x.current);else if(name==="history")history(body,x);else if(name==="chip")chip(body,x);else if(name==="factor")factor(body,x);else if(name==="entry")entry(body,x);else if(name==="kline")kline(body,x);
  }catch(e){if(local===tabRequest&&nav===request){body.replaceChildren();warn(body,e.message)}}
 }
 drawTabs("overview");
}
function overview(root,x){let r=x.current,d=x.diagnosis||{};let p=panel(root);p.append(el("h2",stockName(r)));if(r["資料日期"]!==manifest.trading_date||r["籌碼資料日期"]!==manifest.trading_date)warn(p,"此股仍是較早的資料，請勿視為今日訊號");let grid=el("div",undefined,"metric-grid");p.append(grid);fields(grid,"DT Score",num(r["DeepTrend分數"]),r["狀態"]);fields(grid,r["資產類型"]==="ETF"?"ETF Value":"Entry Score",num(r[r["資產類型"]==="ETF"?"ETF Value Score":"Entry Score"]),r[r["資產類型"]==="ETF"?"ETF布局判讀":"進場判讀"]);fields(grid,"收盤",num(r["收盤價"],2),day(r["資料日期"]));fields(grid,"分數變化",sign(r["分數變化"]));fields(grid,"DT 區間",x.interval?.[0]||"—",d.entry_direction);fields(grid,"區間停留",d.current_streak==null?"—":num(d.current_streak,0)+" 日","歷史中位 "+num(d.median_stay,0)+" 日");p.append(el("p",r["綜合判斷"]||"","muted"));if(d.impact_df?.length){let imp=d.impact_df[0];p.append(el("p","分數變動影響面："+imp.factor+" "+num(imp.ratio)+"%"))}if(x.warning)p.append(el("p","歷史預警因子："+x.warning.factor+" · 命中率 "+num(x.warning.hit_rate)+"% · 樣本 "+x.warning.sample_count));else p.append(el("small","預警因子摘要沿用舊版識別規則；請在因子分析查看事件明細。"))}
function full(root,r){let p=panel(root,"完整分析資料"),list=el("div",undefined,"field-list");for(let [k,v] of Object.entries(r)){let row=el("div");row.append(el("span",columnLabel(k)),el("span",cellText(k,v)));list.append(row)}p.append(list)}
function chart(root,rows,series,ohlc=false){if(!rows.length){empty(root);return}let c=el("canvas");c.setAttribute("role","img");c.setAttribute("aria-label","歷史走勢圖");root.append(c);let legend=el("div",undefined,"legend");for(let [key,label,color] of series){let l=el("span","● "+label);l.style.color=color;legend.append(l)}if(ohlc)legend.prepend(el("span","K 線：紅漲／綠跌"));root.append(legend);function draw(){let w=c.clientWidth,h=c.clientHeight,dpr=window.devicePixelRatio||1;if(!w)return;c.width=w*dpr;c.height=h*dpr;let ctx=c.getContext("2d");ctx.scale(dpr,dpr);const right=14,top=16,bottom=28;let vals=rows.flatMap(r=>series.map(s=>r[s[0]]).concat(ohlc?[r.High,r.Low]:[])).filter(v=>v!==null&&v!==undefined&&Number.isFinite(Number(v))).map(Number);if(!vals.length)return;let min=Math.min(...vals),max=Math.max(...vals);if(max===min){max++;min--}ctx.font="11px system-ui";const pad=Math.max(48,...Array.from({length:5},(_,j)=>ctx.measureText(num(min+(max-min)*j/4,1)).width+12));const x=i=>pad+(w-pad-right)*(i+.5)/rows.length,y=v=>top+(h-top-bottom)*(max-Number(v))/(max-min);ctx.font="11px system-ui";ctx.fillStyle="#94a7ba";ctx.strokeStyle="#29384b";for(let j=0;j<=4;j++){let v=min+(max-min)*j/4,yy=y(v);ctx.beginPath();ctx.moveTo(pad,yy);ctx.lineTo(w-right,yy);ctx.stroke();ctx.fillText(num(v,1),3,yy+3)}if(ohlc){for(let [i,r] of rows.entries()){if(![r.Open,r.High,r.Low,r.Close].every(v=>v!==null&&v!==undefined))continue;let color=r.Close>=r.Open?"#f87171":"#4ade80",a=x(i);ctx.strokeStyle=ctx.fillStyle=color;ctx.beginPath();ctx.moveTo(a,y(r.High));ctx.lineTo(a,y(r.Low));ctx.stroke();let bw=Math.max(1,Math.min(9,(w-pad-right)/rows.length*.65));ctx.fillRect(a-bw/2,Math.min(y(r.Open),y(r.Close)),bw,Math.max(1,Math.abs(y(r.Open)-y(r.Close))))}}for(let [key,label,color] of series){ctx.strokeStyle=color;ctx.lineWidth=1.6;ctx.beginPath();let started=false;rows.forEach((r,i)=>{let v=r[key];if(v===null||v===undefined||!Number.isFinite(Number(v))){started=false;return}if(!started){ctx.moveTo(x(i),y(v));started=true}else ctx.lineTo(x(i),y(v))});ctx.stroke()}ctx.fillStyle="#94a7ba";ctx.fillText(day(rows[0].date||rows[0].snapshot_date),pad,h-8);let last=day(rows.at(-1).date||rows.at(-1).snapshot_date);ctx.fillText(last,Math.max(pad,w-ctx.measureText(last).width-5),h-8)}draw();new ResizeObserver((entries,observer)=>{if(c.isConnected)draw();else observer.disconnect()}).observe(c)}
function history(root,rows){let p=panel(root,"分數歷史");chart(p,rows.slice(-60),[["DeepTrend分數","DT","#75d4ef"],["技術面分數","技術","#f6bd65"],["籌碼分數","籌碼","#b39df8"],["量價分數","量價","#4ade80"]]);let events=rows.filter(r=>r["買賣訊號"]);addTable(p,events.slice().reverse(),["snapshot_date","DeepTrend分數","買賣訊號","收盤價"]);details(p,"查看全部歷史快照",e=>addTable(e,rows.slice().reverse(),["snapshot_date","收盤價","DeepTrend分數","Entry Score","技術面分數","籌碼分數","量價分數","買賣訊號"]))}
function kline(root,x){let p=panel(root,"日 K 線");if(x.mode==="ohlc"){chart(p,x.rows.slice(-75),[["MA5","MA5","#75d4ef"],["MA10","MA10","#f6bd65"],["MA20","MA20","#b39df8"]],true);chart(p,x.rows.slice(-75),[["Volume","成交量","#75d4ef"]]);chart(p,x.rows.slice(-75),[["RSI","RSI","#f6bd65"]])}else{warn(p,"目前僅有舊版收盤快照；尚未取得真實 OHLC，不繪造假 K 線。");chart(p,x.rows.slice(-60),[["收盤價","收盤","#f87171"],["5日線","MA5","#75d4ef"],["10日線","MA10","#f6bd65"],["20日線","MA20","#b39df8"]])}details(p,"查看資料",e=>addTable(e,x.rows.slice().reverse()))}
function chip(root,rows){let p=panel(root,"籌碼查帳");if(!rows.length){empty(p);return}let bar=el("div",undefined,"toolbar"),start=el("input"),end=el("input");start.type=end.type="date";start.setAttribute("aria-label","開始日期");end.setAttribute("aria-label","結束日期");let dates=rows.map(r=>day(r.date)).sort();start.min=end.min=dates[0];start.max=end.max=dates.at(-1);start.value=dates[Math.max(0,dates.length-20)];end.value=dates.at(-1);for(const [input,label] of [[start,"開始日期"],[end,"結束日期"]]){const field=el("label",undefined,"date-field");field.append(el("span",label),input);bar.append(field)}p.append(bar);let area=el("div");p.append(area);function redraw(){area.replaceChildren();if(!start.value||!end.value){warn(area,"請選擇開始與結束日期");return}if(start.value>end.value){warn(area,"開始日期不可晚於結束日期");return}let selected=rows.filter(r=>day(r.date)>=start.value&&day(r.date)<=end.value);if(!selected.length){empty(area,"此日期區間沒有資料");return}let agg=(r)=>({"日期":day(r.date),"外資":hasNumber(r.foreign_net)&&hasNumber(r.foreign_dealer_net)?Number(r.foreign_net)+Number(r.foreign_dealer_net):null,"投信":hasNumber(r.investment_net)?Number(r.investment_net):null,"自營商":hasNumber(r.dealer_net)?Number(r.dealer_net):null,"三大法人":hasNumber(r.total_net)?Number(r.total_net):null});let view=selected.map(agg),grid=el("div",undefined,"metric-grid");area.append(grid);for(let k of ["外資","投信","自營商","三大法人"])fields(grid,k+"（股）",num(view.every(r=>hasNumber(r[k]))?view.reduce((s,r)=>s+r[k],0):null,0));chart(area,view.map(r=>({...r,date:r["日期"]})),[["外資","外資","#75d4ef"],["投信","投信","#f6bd65"],["自營商","自營商","#b39df8"],["三大法人","三大法人","#4ade80"]]);addTable(area,view.slice().reverse());details(area,"完整官方欄位（股）",e=>addTable(e,selected.slice().reverse()))}start.oninput=end.oninput=start.onchange=end.onchange=redraw;redraw()}
function factor(root,x){let p=panel(root,"因子領先分析");addTable(p,x.summary);let bar=el("div",undefined,"toolbar"),sel=el("select");sel.setAttribute("aria-label","領先因子篩選");for(let f of ["全部",...new Set(x.events.map(r=>r.lead_factor))])sel.append(el("option",f));bar.append(sel);p.append(bar);let area=el("div");p.append(area);function draw(){area.replaceChildren();addTable(area,x.events.filter(r=>sel.value==="全部"||r.lead_factor===sel.value).slice().reverse(),["event_date","lead_factor","factor_change","price_drop_after","lead_days","return_1d","return_3d","return_5d","return_10d"])}sel.onchange=draw;draw()}
function entry(root,x){let p=panel(root,"Entry 區間事件");addTable(p,x.summary);p.append(el("h2","DT 與 Entry 組合"));addTable(p,x.groups);details(p,"事件明細",e=>addTable(e,x.events.slice().reverse()))}
async function showTemperature(x){title("市場溫度","以盤後資料計算；市場池為代表樣本，非整體台股。");let pair=el("div",undefined,"pair");main.append(pair);for(let [key,label] of [["observation","觀察池"],["market","市場池"]]){let t=x[key],p=panel(pair,label),g=el("div",undefined,"metric-grid");p.append(g);fields(g,"趨勢",num(t.stats["趨勢結構分數"]),t.stats["趨勢結構狀態"]);fields(g,"攻擊",num(t.stats["攻擊溫度分數"]),t.stats["攻擊溫度狀態"]);fields(g,"股票數",num(t.stats["統計股票數"],0));p.append(el("p",t.stats["綜合判斷"]));p.append(el("small",t.advice[0]+" · "+t.advice[1].join("／")));if(!t.legacy_high60_available||t.change_available<t.stats["統計股票數"])warn(p,"沿用舊版快速溫度算法；60 日高與部分漲跌幅缺資料，不能把缺值當真實零。");details(p,"溫度明細",e=>{let s=Object.entries(t.stats).map(([項目,數值])=>({項目,數值:項目==="收盤創60日高"&&!t.legacy_high60_available?"未提供":(["漲停家數","跌停家數"].includes(項目)&&t.change_available<t.stats["統計股票數"])?"未提供（漲跌幅資料不足）":數值}));addTable(e,s)});details(p,"族群排行",e=>addTable(e,t.groups.slice(0,10),["族群","股票數","強勢比例","熱度分數"]))}let p=panel(main,"池間同步");p.append(el("p",num(x.sync,3)+" · "+x.sync_label));p.append(el("small","沿用舊版七項比例向量相關係數，不是時間序列相關。"));let c=panel(main,"市場池潛力股");let token=request;let rows=await data(manifest.candidates);if(token!==request)return;let grid=el("div",undefined,"cards");grid.append(...rows.map(card));c.append(grid);let etf=panel(main,"ETF 分批觀察");let market=await data(manifest.market);if(token===request)addTable(etf,market.filter(r=>r["資產類型"]==="ETF").sort((a,b)=>(a["ETF Value Score"]??Infinity)-(b["ETF Value Score"]??Infinity)),["股票代號","股票名稱","ETF Value Score","ETF布局判讀","DeepTrend分數","收盤價"])}
function showValidation(x){title("事件驗證","同一檔股票進入不同分數區間時才計一次；歷史樣本不代表未來。");let p=panel(main,"DT 分數區間事件");addTable(p,x.intervals);p=panel(main,"近期訊號追蹤（DT ≥ "+x.threshold+"）");addTable(p,x.tracking,["股票名稱","觸發日","股票代號","DeepTrend分數","追蹤天數","目前報酬","目前價","觸發價","3日","5日","10日","20日"])}
function showHealth(){title("資料健康","最後成功匯出："+manifest.last_success.replace("T"," ").slice(0,19)+"（台北）");let h=manifest.health,p=panel(main),g=el("div",undefined,"metric-grid");p.append(g);fields(g,"資料日期",manifest.trading_date);fields(g,"籌碼日期",h.chip_date);fields(g,"觀察池",h.watchlist_rows+"/"+h.watchlist_expected);fields(g,"市場池",h.universe_rows+"/"+h.universe_expected);fields(g,"分數歷史",num(h.score_history_rows,0));fields(g,"籌碼明細",num(h.chip_rows,0));fields(g,"官方 K線",num(h.kline_stocks,0));if(h.universe_duplicate_rows||h.watchlist_duplicate_rows)warn(p,"來源結果含重複股票代號（市場池 "+h.universe_duplicate_rows+" 筆，觀察池 "+h.watchlist_duplicate_rows+" 筆）；保留舊算法統計以供比對。");let stale=h.watchlist_stale.length+h.universe_stale.length;if(stale)warn(p,"有 "+stale+" 筆池內結果日期較舊（兩池可能重複）；已保留，未冒充最新。");for(let [name,rows] of [["觀察池舊資料",h.watchlist_stale],["市場池舊資料",h.universe_stale]])details(p,name,e=>addTable(e,rows,["股票代號","股票名稱","資料日期","籌碼資料日期"]))}
document.querySelectorAll("#nav button").forEach(b=>b.onclick=()=>navigate(b.dataset.page));
(async()=>{try{let r=await fetch("data/manifest.json",{cache:"no-cache"});if(!r.ok)throw Error("找不到上一份有效資料");manifest=await r.json();if(manifest.schema!==2)throw Error("不支援的資料版本");$("trade-date").textContent="盤後 "+manifest.trading_date;navigate("radar")}catch(e){title("資料尚未準備好");warn(main,e.message);let b=el("button","重新載入");b.onclick=()=>location.reload();main.append(b)}})();

const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
class Element {
 constructor(tag){this.tagName=tag;this.children=[];this.attrs={};this.value='';this.hidden=false;this._text='';this.clientWidth=320;this.offsetWidth=60;this.offsetLeft=0;this.dataset={};this.events={};this.style={};}
 requestSubmit(){this.onsubmit({preventDefault(){}});}
 addEventListener(type,callback){this.events[type]=callback;}
 append(...children){this.children.push(...children);}
 replaceChildren(...children){this.children=children;this._text='';}
 set textContent(value){this._text=String(value);this.children=[];}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
 setAttribute(k,v){this.attrs[k]=v;}
 removeAttribute(k){delete this.attrs[k];}
 querySelector(selector){return this.children.find(x=>x.attrs['aria-pressed']==='true');}
}
function app(mobile=false){
 const main=new Element('main');
 const context=vm.createContext({console,Map,Set,document:{getElementById:()=>main,createElement:t=>new Element(t)},window:{matchMedia:()=>({matches:mobile})}});
 const source=fs.readFileSync(path.join(__dirname,'../web/app.js'),'utf8');
 vm.runInContext(source.slice(0,source.lastIndexOf('document.querySelectorAll("#nav button").forEach(b=>b.onclick')),context);
 return {main,run:s=>vm.runInContext(s,context),context};
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
test('missing values remain distinct from observed zero; labels include units',()=>{
 const a=app();
 for(const v of ['null','undefined','""'])assert.equal(a.run(`cellText('return_5d',${v})`),'—');
 assert.equal(a.run("cellText('return_5d',0)"),'0%');
 assert.equal(a.run("cellText('return_5d',-1.25)"),'-1.25%');
 assert.equal(a.run("columnLabel('snapshot_date')"),'資料日期');
 assert.equal(a.run("columnLabel('return_5d')"),'5日後報酬（%）');
});
test('mobile summary keeps identity first and supports one period or all periods',()=>{
 const a=app(true);a.context.parent=new Element('section');
 a.run(`addTable(parent,[{'1日平均報酬':1,'5日平均報酬':5,'Entry區間':'Entry >= 75','事件數':3}])`);
 const table=a.context.parent.children.at(-1).children[0];
 assert.equal(table.children[0].children[0].children[0].textContent,'Entry區間');
 assert.equal(table.children[0].children[0].children[0].className,'identity');
 assert.ok(table.textContent.includes('5日平均報酬'));
 assert.ok(!table.textContent.includes('1日平均報酬'));
 const select=a.context.parent.children[0].children[1];select.value='all';select.onchange();
 assert.ok(a.context.parent.children.at(-1).textContent.includes('1日平均報酬'));
 const allText=a.context.parent.children.at(-1).textContent;assert.ok(allText.indexOf('1日平均報酬')<allText.indexOf('5日平均報酬'));
});
test('invalid lookup clears previous results, replaces the error, and recovers',async()=>{
 const a=app();a.run(`manifest={trading_date:'2026-12-28'};index={'2330.TW':{name:'台積電',files:{overview:'data/objects/'+ 'a'.repeat(64)+'.json'}}}; selected='2330.TW';mem.set(index[selected].files.overview,Promise.resolve({current:{股票名稱:'台積電',股票代號:'2330.TW',資料日期:'2026-12-28',籌碼資料日期:'2026-12-28'}}));showDiagnosis()`);
 await flush();
 const form=a.main.children.find(x=>x.tagName==='form'),pick=form.children[0],error=a.main.children.find(x=>x.id==='stock-error'),body=a.main.children.at(-1);
 assert.ok(body.textContent.includes('台積電'));
 pick.value='999999';pick.oninput();assert.equal(body.textContent,'');
 form.onsubmit({preventDefault(){}});form.onsubmit({preventDefault(){}});
 assert.equal(body.textContent,'');assert.equal(error.textContent,'查無此股票，請確認代號或名稱後重新查詢。');assert.equal(error.hidden,false);
 pick.value='2330';form.onsubmit({preventDefault(){}});await flush();
 assert.equal(error.hidden,true);assert.ok(body.textContent.includes('台積電'));
});
test('an in-flight stock response cannot restore results after invalid input',async()=>{
 const a=app();let resolve;a.context.pending=new Promise(r=>resolve=r);
 a.run(`manifest={};index={'2330.TW':{name:'台積電',files:{overview:'data/objects/'+ 'a'.repeat(64)+'.json'}}};selected='2330.TW';mem.set(index[selected].files.overview,pending);showDiagnosis()`);
 const form=a.main.children.find(x=>x.tagName==='form'),pick=form.children[0],body=a.main.children.at(-1);
 pick.value='invalid';pick.oninput();form.onsubmit({preventDefault(){}});
 resolve({current:{股票名稱:'台積電',股票代號:'2330.TW'}});await flush();assert.equal(body.textContent,'');
});

test('unavailable sort fields are disabled rather than silently sorted by DT',()=>{
 const a=app();a.run(`manifest={trading_date:'2026-12-28'};radar=[{'股票名稱':'測試','股票代號':'2330.TW','DeepTrend分數':0,'今日漲跌幅':null}];showRadar()`);
 const sort=a.main.children.find(x=>x.className==='toolbar').children[1];
 assert.equal(sort.children.find(x=>x.value==='今日漲跌幅').disabled,true);
 assert.equal(sort.children.find(x=>x.value==='DeepTrend分數').disabled,false);
});
test('temperature masks unavailable observations without changing legacy statistics',async()=>{
 const a=app();a.run(`manifest={candidates:'data/objects/'+ 'a'.repeat(64)+'.json',market:'data/objects/'+ 'a'.repeat(64)+'.json'};mem.set(manifest.candidates,Promise.resolve([]));var tempInput={stats:{'統計股票數':1,'收盤創60日高':0,'漲停家數':0,'跌停家數':0},advice:['',[]],groups:[],legacy_high60_available:false,change_available:0};showTemperature({observation:tempInput,market:tempInput,sync:0,sync_label:''})`);
 await flush();
 const panel=a.main.children.find(x=>x.className==='pair').children[0];
 const detail=panel.children.find(x=>x.tagName==='details');detail.open=true;detail.events.toggle();
 assert.ok(detail.textContent.includes('收盤創60日高未提供'));
 assert.ok(detail.textContent.includes('漲停家數未提供（漲跌幅資料不足）'));
 assert.equal(a.run("tempInput.stats['收盤創60日高']"),0);
});

test('chip totals show missing inputs as missing and preserve observed zero',()=>{
 const a=app();a.context.root=new Element('div');a.run(`chart=()=>{};chip(root,[{date:'2026-12-28',foreign_net:0,investment_net:0,dealer_net:0,total_net:0}])`);
 const panel=a.context.root.children[0],area=panel.children.at(-1),grid=area.children[0];
 assert.equal(grid.children[0].children[1].textContent,'—');
 assert.equal(grid.children[1].children[1].textContent,'0');
});
test('chip date validation does not leave totals from a previous range',()=>{
 const a=app();a.context.root=new Element('div');a.run(`chart=()=>{};chip(root,[{date:'2026-12-28',foreign_net:1,foreign_dealer_net:0,investment_net:2,dealer_net:3,total_net:6}])`);
 const panel=a.context.root.children[0],bar=panel.children[1],area=panel.children.at(-1);
 const start=bar.children[0].children[1];assert.equal(bar.children[0].children[0].textContent,'開始日期');start.value='2026-12-29';start.onchange();
 assert.equal(area.textContent,'開始日期不可晚於結束日期');
 start.value='';start.onchange();assert.equal(area.textContent,'請選擇開始與結束日期');
});

test('chart reserves enough room for large institutional volume labels',()=>{
 const a=app();a.context.root=new Element('div');
 const gridStarts=[],labels=[];
 const ctx={scale(){},beginPath(){},moveTo(x,y){gridStarts.push(x)},lineTo(){},stroke(){},fillRect(){},measureText(text){return {width:String(text).length*7}},fillText(text,x,y){if(x===3)labels.push(String(text).length*7)}};
 a.context.document.createElement=tag=>{const e=new Element(tag);if(tag==='canvas'){e.clientWidth=264;e.clientHeight=280;e.getContext=()=>ctx;}return e;};
 a.context.ResizeObserver=class {observe(){}};
 a.run(`chart(root,[{date:'2026-12-01',amount:-11325997},{date:'2026-12-02',amount:8944482}],[['amount','法人','#fff']])`);
 assert.equal(labels.length,5);assert.ok(gridStarts[0]>=Math.max(...labels)+12);
});

test('explicit Enter submission works with datalist and preserves IME composition',async()=>{
 const a=app();a.run(`manifest={trading_date:'2026-12-28'};index={'2330.TW':{name:'台積電',files:{overview:'data/objects/'+ 'a'.repeat(64)+'.json'}}};selected='2330.TW';mem.set(index[selected].files.overview,Promise.resolve({current:{股票名稱:'台積電',股票代號:'2330.TW'}}));showDiagnosis()`);
 await flush();
 const form=a.main.children.find(x=>x.tagName==='form'),pick=form.children[0],body=a.main.children.at(-1);
 pick.value='2330';pick.oninput();
 let prevented=0;
 pick.onkeydown({key:'Enter',isComposing:true,keyCode:229,preventDefault(){prevented++}});
 assert.equal(prevented,0);assert.equal(body.textContent,'');
 pick.onkeydown({key:'Enter',isComposing:false,keyCode:229,preventDefault(){prevented++}});
 assert.equal(prevented,0);assert.equal(body.textContent,'');
 pick.onkeydown({key:'Enter',isComposing:false,keyCode:13,preventDefault(){prevented++}});
 await flush();assert.equal(prevented,1);assert.equal(pick.value,'2330.TW');assert.ok(body.textContent.includes('台積電'));
});

test('date input updates validation before the native change/blur event',()=>{
 const a=app();a.context.root=new Element('div');a.run(`chart=()=>{};chip(root,[{date:'2026-12-28',foreign_net:1,foreign_dealer_net:0,investment_net:2,dealer_net:3,total_net:6}])`);
 const panel=a.context.root.children[0],bar=panel.children[1],area=panel.children.at(-1),start=bar.children[0].children[1];
 start.value='2026-12-29';start.oninput();assert.equal(area.textContent,'開始日期不可晚於結束日期');
});

test('date identifiers use an unbroken-date column across browser fonts',()=>{
 const a=app(true);a.context.parent=new Element('section');a.run(`addTable(parent,[{snapshot_date:'2026-12-28',收盤價:100}])`);
 const table=a.context.parent.children.at(-1).children[0];assert.equal(table.children[0].children[0].children[0].className,'identity date-identity');
});

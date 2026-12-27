"""HTML template for the monthly report (one self-contained file: no external scripts, fonts or images)."""

MONTHLY_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{
  color-scheme: light;
  --page:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --ring:rgba(11,11,11,.10); --wash:rgba(11,11,11,.04);
  --me:#2a78d6; --partner:#eb6834; --bar:#2a78d6; --soft:#b9b7ae; --gap:rgba(137,135,129,.16);
  --good:#006300; --critical:#d03b3b; --warn-bg:#fff4d6; --warn-ink:#5c4300; --on-fill:#ffffff;
  --track:#cde2fb; --track-warn:#fdebbd; --track-crit:#f5d2d2; --fill-warn:#fab219; --fill-crit:#d03b3b;
}
@media (prefers-color-scheme: dark){
  :root:where(:not([data-theme="light"])){
    color-scheme: dark;
    --page:#0d0d0d; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --muted:#898781;
    --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10); --wash:rgba(255,255,255,.05);
    --me:#3987e5; --partner:#d95926; --bar:#3987e5; --soft:#4a4a46; --gap:rgba(137,135,129,.20);
    --good:#0ca30c; --critical:#ec6a6a; --warn-bg:#3a2f0b; --warn-ink:#f3d78a;
    --track:#0d366b; --track-warn:#4a3a0c; --track-crit:#4a1d1d;
  }
}
:root[data-theme="dark"]{
  color-scheme: dark;
  --page:#0d0d0d; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10); --wash:rgba(255,255,255,.05);
  --me:#3987e5; --partner:#d95926; --bar:#3987e5; --soft:#4a4a46; --gap:rgba(137,135,129,.20);
  --good:#0ca30c; --critical:#ec6a6a; --warn-bg:#3a2f0b; --warn-ink:#f3d78a;
    --track:#0d366b; --track-warn:#4a3a0c; --track-crit:#4a1d1d;
}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px;margin:0;font-weight:650}
h2{font-size:15px;margin:0;font-weight:650}
.sub{color:var(--ink2);font-size:13px}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 16px;margin-bottom:14px}
.filters{display:flex;flex-wrap:wrap;gap:10px 22px;align-items:center;padding:10px 14px;background:var(--surface);border:1px solid var(--ring);border-radius:12px;margin-bottom:14px}
.fgroup{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px}
.flabel{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.chk{display:inline-flex;align-items:center;gap:7px;cursor:pointer;font-size:14px;user-select:none}
.chk input{width:16px;height:16px;margin:0;accent-color:var(--bar)}
.sw{width:10px;height:10px;border-radius:3px;display:inline-block}
.banner{display:flex;gap:10px;background:var(--warn-bg);color:var(--warn-ink);border-radius:12px;padding:10px 14px;margin-bottom:14px;font-size:14px}
.banner b{font-weight:650}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:16px;min-width:0}
.kpis{display:grid;grid-template-columns:1.5fr repeat(var(--n,3),1fr);gap:12px;margin-bottom:12px}
.hero .val{font-size:52px;font-weight:650;line-height:1.05;margin:4px 0 8px;letter-spacing:-.01em}
.tile .val{font-size:26px;font-weight:650;line-height:1.15;margin:4px 0 4px}
.lbl{font-size:13px;color:var(--ink2)}
.delta{font-size:13px;color:var(--ink2);margin-top:2px}
.delta b{color:var(--ink);font-weight:600}
.up{color:var(--good)}
.down{color:var(--critical)}
.meter-card{margin-bottom:12px}
.mhead{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 16px;margin-bottom:8px}
.mhead .big{font-size:22px;font-weight:650}
.mtrack{height:14px;border-radius:7px;background:var(--track);overflow:hidden}
.mtrack.warn{background:var(--track-warn)} .mtrack.crit{background:var(--track-crit)}
.mfill{height:100%;border-radius:7px;background:var(--bar)}
.mtrack.warn .mfill{background:var(--fill-warn)} .mtrack.crit .mfill{background:var(--fill-crit)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-bottom:12px}
.full{grid-column:1/-1}
.chead{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:10px}
.tbtn{font:inherit;font-size:12px;color:var(--ink2);background:transparent;border:1px solid var(--ring);border-radius:8px;padding:3px 9px;cursor:pointer}
.tbtn:hover{background:var(--wash)}
.bars{display:flex;flex-direction:column;gap:7px}
.brow{display:grid;grid-template-columns:minmax(110px,190px) 1fr 84px;align-items:center;gap:10px;font-size:13px;border-radius:6px;padding:1px 2px}
.brow:hover,.brow:focus-visible{background:var(--wash);outline:none}
.brow .bl{color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.brow .track{height:16px;display:flex;align-items:center}
.brow .fill{height:14px;background:var(--bar);border-radius:0 4px 4px 0;min-width:2px}
.brow .bv{text-align:right;font-variant-numeric:tabular-nums;color:var(--ink)}
.cw{overflow-x:auto}
svg.chart{width:100%;height:auto;display:block}
svg.chart.wide{min-width:600px}
svg.chart.mid{min-width:340px}
svg text{font:11px system-ui,-apple-system,"Segoe UI",sans-serif;fill:var(--muted)}
svg .vlab{fill:var(--ink2);font-size:11px}
svg .col:hover,svg .col:focus-visible{opacity:.78;outline:none}
.seg{display:flex;height:28px;gap:2px;margin:6px 0 10px}
.seg>div{display:flex;align-items:center;padding:0 8px;color:var(--on-fill);font-size:12px;font-weight:600;border-radius:4px;overflow:hidden;white-space:nowrap}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--ink2)}
.legend span{display:inline-flex;align-items:center;gap:6px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:6px 8px;text-align:left;border-bottom:1px solid var(--grid)}
th{font-weight:600;color:var(--ink2);font-size:12px}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.tot td{font-weight:650;border-top:1px solid var(--axis);border-bottom:none}
.scroll{overflow-x:auto}
.badge{display:inline-flex;align-items:center;gap:5px;font-size:12px;padding:1px 8px;border-radius:999px;border:1px solid var(--ring)}
.badge.bad{color:var(--critical)} .badge.ok{color:var(--good)}
.note{font-size:12px;color:var(--muted);margin-top:8px}
.empty{color:var(--muted);font-size:13px;padding:14px 0}
#tip{position:fixed;z-index:10;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--axis);border-radius:8px;padding:7px 10px;font-size:12px;max-width:260px;box-shadow:0 4px 14px rgba(0,0,0,.14);display:none}
#tip .tv{font-size:15px;font-weight:650}
#tip .tt{color:var(--ink2)} #tip .td{color:var(--muted);margin-top:2px}
footer{margin-top:18px}
@media (max-width:820px){.kpis{grid-template-columns:1fr 1fr}.hero{grid-column:1/-1}.grid{grid-template-columns:minmax(0,1fr)}.brow{grid-template-columns:minmax(90px,130px) 1fr 76px}.hero .val{font-size:44px}}
@media print{body{background:#fff}.filters,.tbtn{display:none}.card{break-inside:avoid}}
@media (forced-colors:active){.brow .fill,.seg>div{forced-color-adjust:none}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div><h1 id="title">Spend report</h1><div class="sub" id="subtitle"></div></div>
    <div class="sub" id="gen"></div>
  </header>
  <section class="filters" aria-label="Filters">
    <div class="fgroup"><span class="flabel">Who</span>
      <label class="chk"><input type="checkbox" id="f-me" checked><span class="sw" style="background:var(--me)"></span><span id="n-me">Me</span></label>
      <label class="chk"><input type="checkbox" id="f-partner" checked><span class="sw" style="background:var(--partner)"></span><span id="n-partner">Partner</span></label>
    </div>
    <div class="fgroup"><span class="flabel">Costs</span>
      <label class="chk"><input type="checkbox" id="f-personal" checked>Personal</label>
      <label class="chk"><input type="checkbox" id="f-household" checked>Household</label>
    </div>
    <div class="fgroup"><span class="flabel">Business trips</span>
      <label class="chk"><input type="checkbox" id="f-excl" checked>Leave out reimbursable expenses</label>
    </div>
    <div class="fgroup"><span class="flabel">Income</span>
      <label class="chk"><input type="checkbox" id="f-income" checked>Show income</label>
    </div>
  </section>
  <div id="banner"></div>
  <section class="kpis" id="kpis"></section>
  <section id="meter"></section>
  <section class="grid" id="grid"></section>
  <footer id="quality"></footer>
</div>
<div id="tip" role="tooltip"></div>
<script>
(function(){
"use strict";
var D = /*__DATA__*/null;
if(!D){ document.body.textContent = "No data embedded in this report."; return; }
var SPEND=["purchase","refund","loan_payment","fee","interest"], REIMB=["claimable","claimed","reimbursed"];
var M=D.month, MONTHS=D.months, PREV=MONTHS[2], PRIOR3=MONTHS.slice(0,3);
var st={me:true,partner:true,personal:true,household:true,excl:true,income:true,tbl:{}};
try{ if(window.localStorage.getItem("tms-show-income")==="0") st.income=false; }catch(e){}
function $(id){return document.getElementById(id);}
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
var cad0=new Intl.NumberFormat("en-CA",{style:"currency",currency:"CAD",maximumFractionDigits:0});
var cad2=new Intl.NumberFormat("en-CA",{style:"currency",currency:"CAD"});
function m0(c){return cad0.format(c/100);} function m2(c){return cad2.format(c/100);}
function compact(c){var d=c/100; if(d>=1000){return "$"+(d/1000).toFixed(1).replace(/\.0$/,"")+"K";} return "$"+Math.round(d);}
function monthName(m){var p=m.split("-");return new Date(+p[0],+p[1]-1,1).toLocaleString("en-CA",{month:"long",year:"numeric"});}
function mon(m){var p=m.split("-");return new Date(+p[0],+p[1]-1,1).toLocaleString("en-CA",{month:"short"});}
function dayLabel(iso){var p=iso.split("-");return new Date(+p[0],+p[1]-1,+p[2]).toLocaleString("en-CA",{month:"short",day:"numeric"});}
function rangeLabel(a,b){var x=dayLabel(a),y=dayLabel(b); if(a===b) return x; return x+(x.split(" ")[0]===y.split(" ")[0]? "–"+y.split(" ")[1] : " – "+y);}
var SMALL={THE:1,AND:1,FOR:1,OF:1,BAR:1,CAR:1,PRO:1,HOT:1,SUP:1,DE:1,LA:1,LE:1,DU:1,ONE:1,WEB:1,NEW:1};
function title(s){return String(s).split(/(\s+|\/)/).map(function(w){ if(!/[A-Za-z]/.test(w)) return w; var u=w.toUpperCase(),l=u.replace(/[^A-Z]/g,""); if(w===u && l.length<=3 && !SMALL[l]) return u; return w.charAt(0).toUpperCase()+w.slice(1).toLowerCase(); }).join("");}
function acctName(id){ if(id.indexOf("td_visa")===0) return "TD Aeroplan Visa"; if(id.indexOf("walmart_mc")===0) return "Walmart Mastercard"; if(id.indexOf("homedepot")===0) return "Home Depot Card"; if(id.indexOf("td_chequing")===0) return "TD Chequing"; return id.replace(/_/g," "); }
function owner(p){return (D.owners&&D.owners[p])||p;}
function sum(a,f){var s=0;for(var i=0;i<a.length;i++)s+=f(a[i]);return s;}
function amt(r){return r.a;}
function inScope(r,ignoreWho){ if(!ignoreWho && !st[r.p]) return false; if(r.t==="income") return true; return r.b==="household"?st.household:st.personal; }
function spendRows(m,o){o=o||{};return D.rows.filter(function(r){return SPEND.indexOf(r.t)>=0 && r.d.indexOf(m)===0 && inScope(r,o.ignoreWho) && (o.keepReimb || !(st.excl && REIMB.indexOf(r.r)>=0));});}
function incomeRows(m){return D.rows.filter(function(r){return r.t==="income" && r.d.indexOf(m)===0 && st[r.p];});}
function group(rows,key){var m={},out=[];rows.forEach(function(r){var k=key(r);if(!m[k]){m[k]={k:k,net:0,n:0};out.push(m[k]);}m[k].net+=r.a;m[k].n++;});return out;}
function brandOf(r){return r.g||title(r.m);}
function merchantAgg(rows){var m={},out=[];rows.forEach(function(r){var k=brandOf(r),g=m[k];if(!g){g=m[k]={k:k,net:0,n:0,buy:0,buyN:0,ref:0,refN:0};out.push(g);}g.net+=r.a;g.n++;if(r.a<0){g.ref+=-r.a;g.refN++;}else{g.buy+=r.a;g.buyN++;}});return out;}
function scopeAccts(){var s={};D.rows.forEach(function(r){if(inScope(r))s[r.acct]=1;});return s;}
function gapInfo(m,all){var sc=scopeAccts(),out=[];(D.coverage[m]?D.coverage[m].accounts:[]).forEach(function(a){if(a.gaps.length&&(all||sc[a.account]))out.push(a);});return out;}
function isPartial(m){var c=D.coverage[m]; if(!c) return false; if(m===M&&!D.month_over) return true; return gapInfo(m).length>0;}
function delta(cur,base,label){ if(!base) return '<div class="delta">No '+esc(label)+' to compare</div>'; var d=cur-base,pct=Math.round(Math.abs(d)/Math.abs(base)*100),ar=d>0?"▲":d<0?"▼":"–",cls=d>0?"up":d<0?"down":""; return '<div class="delta"><span class="'+cls+'" aria-hidden="true">'+ar+'</span> <b>'+m0(Math.abs(d))+'</b> ('+pct+'%) '+(d>0?"more":d<0?"less":"same")+' than '+esc(label)+'</div>'; }

/* ---------- tooltip ---------- */
var tip=$("tip");
function tipFor(el,x,y){
  tip.textContent=""; var v=document.createElement("div"); v.className="tv"; v.textContent=el.getAttribute("data-v")||"";
  var t=document.createElement("div"); t.className="tt"; t.textContent=el.getAttribute("data-t")||"";
  tip.appendChild(v); tip.appendChild(t);
  var d=el.getAttribute("data-d"); if(d){var e=document.createElement("div"); e.className="td"; e.textContent=d; tip.appendChild(e);}
  tip.style.display="block"; var w=tip.offsetWidth,h=tip.offsetHeight;
  tip.style.left=Math.max(6,Math.min(x+14,window.innerWidth-w-6))+"px"; tip.style.top=Math.max(6,Math.min(y+14,window.innerHeight-h-6))+"px";
}
document.addEventListener("pointermove",function(e){var el=e.target.closest&&e.target.closest("[data-t]"); if(!el){tip.style.display="none";return;} tipFor(el,e.clientX,e.clientY);});
document.addEventListener("pointerleave",function(){tip.style.display="none";});
document.addEventListener("focusin",function(e){var el=e.target.closest&&e.target.closest("[data-t]"); if(el){var r=el.getBoundingClientRect(); tipFor(el,r.left+r.width/2,r.top);}});
document.addEventListener("focusout",function(){tip.style.display="none";});
document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("[data-tg]"); if(b){var k=b.getAttribute("data-tg"); st.tbl[k]=!st.tbl[k]; render();}});

/* ---------- building blocks ---------- */
function card(id,ttl,sub,chart,table,cls){var t=!!st.tbl[id]; return '<article class="card '+(cls||"")+'"><div class="chead"><div><h2>'+esc(ttl)+'</h2>'+(sub?'<div class="sub">'+esc(sub)+'</div>':'')+'</div>'+(table?'<button class="tbtn" data-tg="'+id+'" aria-pressed="'+t+'">'+(t?"Chart":"Table")+'</button>':'')+'</div>'+(t&&table?table:chart)+'</article>';}
function tbl(head,rows,numFrom,totalRow){
  var h='<div class="scroll"><table><thead><tr>'+head.map(function(x,i){return '<th'+(i>=numFrom?' class="n"':'')+'>'+esc(x)+'</th>';}).join("")+'</tr></thead><tbody>';
  rows.forEach(function(r){h+='<tr>'+r.map(function(c,i){return '<td'+(i>=numFrom?' class="n"':'')+'>'+(c&&c.html!==undefined?c.html:esc(c))+'</td>';}).join("")+'</tr>';});
  if(totalRow) h+='<tr class="tot">'+totalRow.map(function(c,i){return '<td'+(i>=numFrom?' class="n"':'')+'>'+(c&&c.html!==undefined?c.html:esc(c))+'</td>';}).join("")+'</tr>';
  return h+'</tbody></table></div>';
}
function barsHtml(items,aria){
  if(!items.length) return '<div class="empty">Nothing to show for this selection.</div>';
  var max=Math.max.apply(null,items.map(function(i){return i.val;}));
  return '<div class="bars" role="list" aria-label="'+esc(aria)+'">'+items.map(function(i){
    return '<div class="brow" role="listitem" tabindex="0" data-t="'+esc(i.label)+'" data-v="'+esc(m2(i.val))+'" data-d="'+esc(i.tip||"")+'"><span class="bl">'+esc(i.label)+'</span><span class="track"><span class="fill" style="width:'+Math.max(1,i.val/max*100)+'%"></span></span><span class="bv">'+esc(m0(i.val))+'</span></div>';
  }).join("")+'</div>';
}
function niceMax(v){ if(v<=0) return 10000; var e=Math.pow(10,Math.floor(Math.log10(v))),f=v/e,n=f<=1?1:f<=2?2:f<=2.5?2.5:f<=5?5:10; return n*e; }
function colChart(o){
  var W=o.W,H=o.H,ml=46,mr=8,mt=18,mb=28,pw=W-ml-mr,ph=H-mt-mb,n=o.vals.length,slot=pw/n,bw=Math.min(o.maxBw,slot-4);
  var max=niceMax(Math.max.apply(null,o.vals.concat([1])));
  var s='<div class="cw"><svg class="chart '+(W>600?"wide":"mid")+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(o.aria)+'">';
  (o.gaps||[]).forEach(function(i){s+='<rect x="'+(ml+i*slot)+'" y="'+mt+'" width="'+slot+'" height="'+ph+'" fill="var(--gap)"/>';});
  [0,0.5,1].forEach(function(f){var y=mt+ph-f*ph; s+='<line x1="'+ml+'" x2="'+(W-mr)+'" y1="'+y+'" y2="'+y+'" stroke="'+(f===0?"var(--axis)":"var(--grid)")+'" stroke-width="1"/><text x="'+(ml-6)+'" y="'+(y+4)+'" text-anchor="end">'+compact(max*f)+'</text>';});
  o.vals.forEach(function(v,i){
    var p=Math.max(v,0),h=p>0?Math.max(2,p/max*ph):0,x=ml+i*slot+(slot-bw)/2,y=mt+ph-h,r=Math.min(4,h);
    s+='<g class="col" tabindex="0" data-t="'+esc(o.tipT[i])+'" data-v="'+esc(m2(v))+'" data-d="'+esc(o.tipD[i]||"")+'"><rect x="'+(ml+i*slot)+'" y="'+mt+'" width="'+slot+'" height="'+ph+'" fill="transparent"/>';
    if(h>0) s+='<path d="M'+x+','+(y+h)+' L'+x+','+(y+r)+' Q'+x+','+y+' '+(x+r)+','+y+' L'+(x+bw-r)+','+y+' Q'+(x+bw)+','+y+' '+(x+bw)+','+(y+r)+' L'+(x+bw)+','+(y+h)+' Z" fill="'+o.fills[i]+'"/>';
    if(o.labelAll||(o.labelIdx&&o.labelIdx.indexOf(i)>=0)) s+='<text class="vlab" x="'+(x+bw/2)+'" y="'+(y-5)+'" text-anchor="middle">'+compact(v)+'</text>';
    s+='</g>';
    if(o.xlabels[i]) s+='<text x="'+(ml+i*slot+slot/2)+'" y="'+(H-9)+'" text-anchor="middle">'+esc(o.xlabels[i])+'</text>';
  });
  return s+'</svg></div>';
}

/* ---------- sections ---------- */
function renderHeader(){
  $("title").textContent="Spend report · "+monthName(M);
  var who=(st.me&&st.partner)?owner("me")+" + "+owner("partner")+" (combined)":st.me?owner("me"):owner("partner");
  var cost=(st.personal&&st.household)?"personal and household costs":st.personal?"personal costs only":"household costs only";
  $("subtitle").textContent="Showing "+who+" · "+cost+(st.excl?" · reimbursable business expenses left out":" · business expenses included");
  $("gen").textContent="Built "+D.generated_at.replace("T"," ")+" from your loaded statements";
}
function renderBanner(){
  var g=gapInfo(M), parts=[];
  g.forEach(function(a){parts.push(esc(acctName(a.account))+" has no data for "+a.gaps.map(function(r){return rangeLabel(r[0],r[1]);}).join(", "));});
  var msg="";
  if(!D.month_over) msg+="<b>"+esc(monthName(M))+" is still in progress.</b> ";
  else if(parts.length) msg+="<b>"+esc(monthName(M))+" is incomplete.</b> ";
  if(parts.length) msg+=parts.join("; ")+". Spending on those accounts is understated until the next statement is loaded.";
  var earlier=[],earlyMonths=MONTHS.slice(0,3).filter(function(m){var g=gapInfo(m);g.forEach(function(a){if(earlier.indexOf(acctName(a.account))<0)earlier.push(acctName(a.account));});return g.length>0;});
  if(earlyMonths.length) msg+=(msg?"<br>":"<b>Earlier months are incomplete.</b> ")+"Comparisons use "+esc(earlyMonths.map(mon).join(", "))+", which are missing statements for "+esc(earlier.join(", "))+", so they are not like-for-like. Add those statements to see true trends.";
  $("banner").innerHTML=msg?'<div class="banner" role="status"><span aria-hidden="true">⚠</span><div>'+msg+'</div></div>':"";
}
function renderKpis(){
  var cur=sum(spendRows(M),amt), last=sum(spendRows(PREV),amt);
  var avg=sum(PRIOR3,function(m){return sum(spendRows(m),amt);})/3;
  var gross=sum(spendRows(M,{keepReimb:true}),amt), reimb=gross-cur;
  var inc=incomeRows(M), incC=sum(inc,function(r){return -r.a-(st.excl?r.lk:0);});
  var hasInc=inc.length>0, awaiting=st.me?Math.round((D.claims_totals.awaiting_dollars||0)*100):0;
  var pl=isPartial(PREV)?", partial data":"", al=PRIOR3.some(isPartial)?" (partial data)":"";
  var part=isPartial(M)?" · partial data":"";
  var heroSub=(st.excl&&reimb>0)?'<div class="delta">Leaves out <b>'+m0(reimb)+'</b> of reimbursable business expenses</div>':(!st.excl&&reimb>0?'<div class="delta">Includes <b>'+m0(reimb)+'</b> of business expenses</div>':'');
  var h='<div class="card hero"><div class="lbl">Net spend'+esc(part)+'</div><div class="val">'+m0(cur)+'</div>'+delta(cur,last,"last month ("+mon(PREV)+pl+")")+delta(cur,avg,"the "+mon(PRIOR3[0])+"–"+mon(PRIOR3[2])+" average"+al)+heroSub+'</div>';
  if(st.income){
  h+='<div class="card tile"><div class="lbl">Income</div><div class="val">'+(hasInc?m0(incC):"—")+'</div><div class="delta">'+(hasInc?(st.excl?"After reimbursements paid in your pay":"Deposits as received"):"None for this selection")+'</div></div>';
  h+='<div class="card tile"><div class="lbl">Income minus spend</div><div class="val">'+(hasInc?m0(incC-cur):"—")+'</div><div class="delta">'+(hasInc?(incC-cur>=0?"Left over":"Spent more than earned"):"Needs income to compare")+'</div></div>';
  }
  h+='<div class="card tile"><div class="lbl">Awaiting reimbursement</div><div class="val">'+(st.me?m0(awaiting):"—")+'</div><div class="delta">'+(st.me?(awaiting?"Business expenses not yet repaid":"Nothing outstanding"):"Applies to "+esc(owner("me")))+'</div></div>';
  $("kpis").style.setProperty("--n",st.income?3:1);
  $("kpis").innerHTML=h;
}
function renderMeter(){
  var cur=Math.max(0,sum(spendRows(M),amt)), inc=incomeRows(M), incC=sum(inc,function(r){return -r.a-(st.excl?r.lk:0);}), el=$("meter");
  if(!inc.length||incC<=0){ el.innerHTML='<div class="card meter-card"><div class="lbl">Spending vs income</div><div class="delta">No income recorded for this selection, so there is nothing to compare spending with.</div></div>'; return; }
  var pct=cur/incC*100, lvl=pct>100?"crit":pct>=85?"warn":"ok", part=isPartial(M)?" \u00B7 partial data":"";
  var status=lvl==="crit"?"\u26A0 Spending is over income":lvl==="warn"?"\u26A0 Close to income":"\u2713 Within income";
  var fill='<div class="mfill" style="width:'+Math.max(0,Math.min(100,pct))+'%"></div>';
  var h;
  if(st.income){
    var amounts=m0(cur)+" spent of "+m0(incC)+" income"+(st.excl?" (after reimbursements)":"");
    h='<div class="mhead"><div><span class="big">'+Math.round(pct)+'%</span> <span class="lbl">of income spent'+part+'</span></div><div class="lbl">'+esc(status)+'</div></div>'+
      '<div class="mtrack '+lvl+'" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+Math.min(100,Math.round(pct))+'" aria-label="Share of income spent" tabindex="0" data-t="Spending vs income" data-v="'+Math.round(pct)+'%" data-d="'+esc(amounts)+'">'+fill+'</div>'+
      '<div class="note">'+esc(amounts)+'</div>';
  } else {
    h='<div class="mhead"><div><span class="lbl"><b>Spending vs income</b>'+part+'</span></div><div class="lbl">'+esc(status)+'</div></div>'+
      '<div class="mtrack '+lvl+'" role="img" aria-label="Spending compared with income (values hidden): '+esc(status.replace(/^\S+\s/,""))+'">'+fill+'</div>'+
      '<div class="note">Income and percentages are hidden.</div>';
  }
  el.innerHTML='<div class="card meter-card">'+h+'</div>';
}
function renderGrid(){
  var rows=spendRows(M), total=sum(rows.filter(function(r){return true;}),amt), h="";
  /* categories */
  var cats=group(rows,function(r){return r.c||"Uncategorized";}).filter(function(c){return c.net>0;}).sort(function(a,b){return b.net-a.net;});
  var pos=sum(cats,function(c){return c.net;});
  var catBars=barsHtml(cats.map(function(c){return {label:c.k,val:c.net,tip:c.n+" transactions · "+(pos?Math.round(c.net/pos*100):0)+"% of spending"};}),"Spending by category");
  var catTbl=tbl(["Category","Amount","Share","Transactions"],cats.map(function(c){return [c.k,m2(c.net),(pos?Math.round(c.net/pos*100):0)+"%",String(c.n)];}),1,["Total",m2(pos),"",String(sum(cats,function(c){return c.n;}))]);
  h+=card("cat","Where the money went","Net of refunds, by category",catBars,catTbl);
  /* monthly trend */
  var mv=MONTHS.map(function(m){return sum(spendRows(m),amt);});
  var mchart=colChart({W:520,H:230,maxBw:24,vals:mv,labelAll:true,
    fills:MONTHS.map(function(m){return m===M?"var(--bar)":"var(--soft)";}),
    xlabels:MONTHS.map(function(m){return mon(m)+(isPartial(m)?"*":"");}),
    tipT:MONTHS.map(function(m){return monthName(m)+(isPartial(m)?" (partial data)":"");}),
    tipD:MONTHS.map(function(m){return spendRows(m).length+" transactions";}),aria:"Net spend by month"});
  var mtbl=tbl(["Month","Net spend","Data"],MONTHS.map(function(m,i){return [monthName(m),m2(mv[i]),isPartial(m)?"Partial":"Complete"];}),1);
  h+=card("trend","Spending by month","This month highlighted"+(MONTHS.some(isPartial)?" · * partial data":""),mchart,mtbl);
  /* daily */
  var p=M.split("-"),nd=new Date(+p[0],+p[1],0).getDate(),dv=[],dn=[],xl=[],gaps=[],today=D.today;
  for(var d=1;d<=nd;d++){var iso=M+"-"+(d<10?"0"+d:d); var rs=rows.filter(function(r){return r.d===iso;}); dv.push(sum(rs,amt)); dn.push(rs.length); xl.push(d===1||d%5===0?String(d):"");}
  var gd={}; gapInfo(M).forEach(function(a){a.gaps.forEach(function(g){var s=+g[0].slice(8),e=+g[1].slice(8);for(var k=s;k<=e;k++)gd[k]=1;});});
  Object.keys(gd).forEach(function(k){gaps.push(+k-1);});
  var mi=dv.indexOf(Math.max.apply(null,dv));
  var dchart=colChart({W:720,H:230,maxBw:16,vals:dv,labelIdx:dv[mi]>0?[mi]:[],fills:dv.map(function(){return "var(--bar)";}),xlabels:xl,gaps:gaps,
    tipT:dv.map(function(v,i){return dayLabel(M+"-"+(i+1<10?"0"+(i+1):i+1));}),tipD:dn.map(function(n){return n+" transactions";}),aria:"Net spending by day"});
  var dtbl=tbl(["Day","Net spend","Transactions"],dv.map(function(v,i){return [dayLabel(M+"-"+(i+1<10?"0"+(i+1):i+1)),m2(v),String(dn[i])];}).filter(function(r,i){return dn[i]>0;}),1);
  h+=card("daily","Day by day",(gaps.length?"Shaded days: some accounts have no statement data yet":"Net spending each day"),dchart,dtbl,"full");
  /* merchants */
  var mer=merchantAgg(rows).filter(function(c){return c.net>0;}).sort(function(a,b){return b.net-a.net;}).slice(0,10);
  h+=card("mer","Top merchants","Ten largest: purchases minus refunds, grouped by brand",barsHtml(mer.map(function(c){return {label:c.k,val:c.net,tip:c.buyN+" purchase"+(c.buyN===1?"":"s")+" "+m0(c.buy)+(c.refN?" \u00B7 "+c.refN+" refund"+(c.refN===1?"":"s")+" -"+m0(c.ref):"")};}),"Top merchants"),
    tbl(["Merchant","Net","Purchases","Refunds"],mer.map(function(c){return [c.k,m2(c.net),m2(c.buy),c.refN?"-"+m2(c.ref):"\u2014"];}),1));
  /* who paid */
  if(st.me&&st.partner){
    var all=spendRows(M,{ignoreWho:true}), me=sum(all.filter(function(r){return r.p==="me";}),amt), pa=sum(all.filter(function(r){return r.p==="partner";}),amt), tt=me+pa;
    var pm=tt>0?Math.max(0,me)/tt*100:0, pp=tt>0?Math.max(0,pa)/tt*100:0;
    var seg='<div class="seg" role="img" aria-label="Share of spending by person">'+
      '<div data-t="'+esc(owner("me"))+'" data-v="'+esc(m2(me))+'" data-d="'+Math.round(pm)+'% of spending" tabindex="0" style="width:'+pm+'%;background:var(--me)">'+(pm>=16?esc(owner("me"))+" "+Math.round(pm)+"%":"")+'</div>'+
      '<div data-t="'+esc(owner("partner"))+'" data-v="'+esc(m2(pa))+'" data-d="'+Math.round(pp)+'% of spending" tabindex="0" style="width:'+pp+'%;background:var(--partner)">'+(pp>=16?esc(owner("partner"))+" "+Math.round(pp)+"%":"")+'</div></div>'+
      '<div class="legend"><span><i class="sw" style="background:var(--me)"></i>'+esc(owner("me"))+'</span><span><i class="sw" style="background:var(--partner)"></i>'+esc(owner("partner"))+'</span></div>'+
      '<div class="note">'+esc(owner("me"))+" "+m2(me)+" · "+esc(owner("partner"))+" "+m2(pa)+'. Who paid is set by the card; household costs are shared.</div>';
    h+=card("who","Who paid","Share of net spending",seg,tbl(["Person","Net spend","Share"],[[owner("me"),m2(me),Math.round(pm)+"%"],[owner("partner"),m2(pa),Math.round(pp)+"%"]],1));
  }
  $("grid").innerHTML=h+renderTables(rows);
}
function renderTables(rows){
  var h="";
  /* category comparison */
  var names={}; [M,PREV].concat(PRIOR3).forEach(function(m){spendRows(m).forEach(function(r){names[r.c||"Uncategorized"]=1;});});
  var byM={}; [M,PREV].concat(PRIOR3).forEach(function(m){var o={};group(spendRows(m),function(r){return r.c||"Uncategorized";}).forEach(function(g){o[g.k]=g.net;});byM[m]=o;});
  var list=Object.keys(names).map(function(c){var cur=byM[M][c]||0,last=byM[PREV][c]||0,avg=((byM[PRIOR3[0]][c]||0)+(byM[PRIOR3[1]][c]||0)+(byM[PRIOR3[2]][c]||0))/3;return {c:c,cur:cur,last:last,avg:avg};}).filter(function(x){return Math.abs(x.cur)+Math.abs(x.avg)>0;}).sort(function(a,b){return b.cur-a.cur;});
  function dv(x){var d=x.cur-x.avg; return {html:'<span class="'+(d>0?"up":d<0?"down":"")+'" aria-hidden="true">'+(d>0?"▲":d<0?"▼":"–")+'</span> '+esc(m0(Math.abs(d)))};}
  var T={cur:sum(list,function(x){return x.cur;}),last:sum(list,function(x){return x.last;}),avg:sum(list,function(x){return x.avg;})};
  h+=card("cmp","How this month compares","This month against last month and the "+mon(PRIOR3[0])+"–"+mon(PRIOR3[2])+" average",
    tbl(["Category",mon(M),mon(PREV),"3-mo avg","This month vs avg"],list.map(function(x){return [x.c,m0(x.cur),m0(x.last),m0(x.avg),dv(x)];}),1,["Total",m0(T.cur),m0(T.last),m0(T.avg),dv(T)]),null,"full");
  /* subscriptions */
  var subs=group(rows.filter(function(r){return r.c==="Subscriptions & Digital";}),function(r){return title(r.m);}).sort(function(a,b){return b.net-a.net;});
  var seen=function(k){var s={};D.rows.forEach(function(r){if(r.c==="Subscriptions & Digital"&&inScope(r)&&title(r.m)===k)s[r.d.slice(0,7)]=1;});return Object.keys(s).length;};
  h+=card("subs","Subscriptions & digital","Charged this month",subs.length?tbl(["Service","This month","Months seen (of 4)"],subs.map(function(s){return [s.k,m2(s.net),String(seen(s.k))];}),1,["Total",m2(sum(subs,function(s){return s.net;})),""]):'<div class="empty">No subscriptions this month for this selection.</div>',null);
  /* largest */
  var big=rows.filter(function(r){return r.t==="purchase"&&r.a>0;}).sort(function(a,b){return b.a-a.a;}).slice(0,8);
  h+=card("big","Largest purchases","Single purchases before any refund, biggest first",big.length?tbl(["Date","Merchant","Category","Who","Amount"],big.map(function(r){return [dayLabel(r.d),title(r.m),r.c||"Uncategorized",owner(r.p),m2(r.a)];}),4):'<div class="empty">No purchases for this selection.</div>',null);
  /* refunds */
  var refs=rows.filter(function(r){return r.t==="refund"&&r.a<0;}).sort(function(a,b){return a.a-b.a;});
  h+=card("refunds","Refunds & returns",refs.length?refs.length+" this month \u00B7 "+m0(-sum(refs,amt))+" back":"None this month",refs.length?tbl(["Date","Merchant","Category","Amount"],refs.map(function(r){return [dayLabel(r.d),brandOf(r),r.c||"Uncategorized",m2(r.a)];}),3,["Total","","",m2(sum(refs,amt))]):'<div class="empty">No refunds this month for this selection.</div>',null,"full");
  /* fees */
  var fees=rows.filter(function(r){return r.t==="fee"||r.t==="interest";});
  h+=card("fees","Fees & interest","Bank fees, card fees and interest charges",fees.length?tbl(["Date","Item","Account","Amount"],fees.map(function(r){return [dayLabel(r.d),title(r.m),acctName(r.acct),m2(r.a)];}),3,["Total","","",m2(sum(fees,amt))]):'<div class="empty">No fees or interest this month for this selection.</div>',null);
  /* income */
  var inc=incomeRows(M);
  if(st.income)h+=card("inc","Income","Deposits this month"+(st.excl?", after reimbursements included in your pay":""),inc.length?tbl(["Date","Source","Deposit","Reimbursement in it","Income"],inc.map(function(r){return [dayLabel(r.d),title(r.m),m2(-r.a),m2(r.lk),m2(-r.a-(st.excl?r.lk:0))];}),2,["Total","",m2(sum(inc,function(r){return -r.a;})),m2(sum(inc,function(r){return r.lk;})),m2(sum(inc,function(r){return -r.a-(st.excl?r.lk:0);}))]):'<div class="empty">No income recorded for this selection.</div>',null);
  /* reimbursements */
  if(st.me&&D.claims.length){
    var T2=D.claims_totals;
    h+=card("reimb","Reimbursable business expenses","Claims tagged to "+owner("me")+" · ages measured at "+dayLabel(D.claims_as_of)+" · awaiting "+m0(Math.round(T2.awaiting_dollars*100))+" · flagged after "+T2.overdue_after_days+" days",
      tbl(["Claim","Spent","Repaid","Awaiting","Status"],D.claims.map(function(c){
        var b=c.outstanding_cents===0?'<span class="badge ok"><span aria-hidden="true">✓</span> Settled</span>':c.overdue?'<span class="badge bad"><span aria-hidden="true">⚠</span> Overdue · '+c.age_days+' days</span>':'<span class="badge"><span aria-hidden="true">●</span> Open'+(c.age_days!=null?" · "+c.age_days+" days":"")+'</span>';
        return [c.claim_label,m2(c.claim_net_cents),m2(c.reimbursed_cents),m2(c.outstanding_cents),{html:b}];}),1),null,"full");
  }
  return h;
}
function renderQuality(){
  var q=D.quality,cov=D.coverage[M],h='<div class="card"><h2>About this data</h2><div class="scroll"><table><thead><tr><th>Account</th><th>Statement coverage for '+esc(monthName(M))+'</th></tr></thead><tbody>';
  cov.accounts.forEach(function(a){var s=a.gaps.length?'<span class="badge bad"><span aria-hidden="true">⚠</span> Missing '+esc(a.gaps.map(function(r){return rangeLabel(r[0],r[1]);}).join(", "))+'</span>':'<span class="badge ok"><span aria-hidden="true">✓</span> Complete'+(a.data_through?" through "+esc(dayLabel(a.data_through)):"")+'</span>'; h+='<tr><td>'+esc(acctName(a.account))+'</td><td>'+s+'</td></tr>';});
  h+='</tbody></table></div><div class="note">';
  h+=(q.uncategorized?esc(q.uncategorized)+" transactions have no category yet. ":"Every transaction is categorized. ");
  if(q.future_dated) h+=esc(q.future_dated)+" rows are dated after the day this report was built (pending). ";
  q.needs_review.forEach(function(r){h+=esc(r.n)+" flagged: "+esc(r.reason)+". ";});
  h+='Spending is counted by transaction date. Card payments and transfers between your accounts are not spending. Amounts are in Canadian dollars.</div></div>';
  $("quality").innerHTML=h;
}
function render(){renderHeader();renderBanner();renderKpis();renderMeter();renderGrid();renderQuality();}

/* ---------- filters ---------- */
function bind(id,key,pair){ var el=$(id); el.addEventListener("change",function(){ st[key]=el.checked; if(!st[pair[0]]&&!st[pair[1]]){ st[key]=true; el.checked=true; } render(); }); }
bind("f-me","me",["me","partner"]); bind("f-partner","partner",["me","partner"]);
bind("f-personal","personal",["personal","household"]); bind("f-household","household",["personal","household"]);
$("f-excl").addEventListener("change",function(){st.excl=this.checked;render();});
$("f-income").checked=st.income;
$("f-income").addEventListener("change",function(){st.income=this.checked;try{window.localStorage.setItem("tms-show-income",this.checked?"1":"0");}catch(e){} render();});
$("n-me").textContent=owner("me"); $("n-partner").textContent=owner("partner");
render();
})();
</script>
</body>
</html>
'''

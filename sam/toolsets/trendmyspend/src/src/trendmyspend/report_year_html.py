"""HTML template for the yearly report. Shares its styling and helper code with the monthly template so both
reports look and behave the same (same filters, same refund netting, same income switch)."""
from .report_html import MONTHLY_TEMPLATE

_CSS = MONTHLY_TEMPLATE[MONTHLY_TEMPLATE.index("<style>") + 7:MONTHLY_TEMPLATE.index("</style>")]
_HELP = MONTHLY_TEMPLATE[MONTHLY_TEMPLATE.index('var SPEND='):MONTHLY_TEMPLATE.index("/* ---------- sections")]
_HELP = _HELP.replace("var M=D.month, MONTHS=D.months, PREV=MONTHS[2], PRIOR3=MONTHS.slice(0,3);", "var M=D.month, MONTHS=D.months;", 1)
assert "MONTHS=D.months;" in _HELP

_BODY = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
/*__CSS__*/
.hm{font-variant-numeric:tabular-nums}
td.z{color:var(--muted)}
.cmpwrap{max-height:560px;overflow:auto}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div><h1 id="title">Yearly report</h1><div class="sub" id="subtitle"></div></div>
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
/*__HELP__*/

/* ---------- yearly helpers ---------- */
var NM=MONTHS.length;
function spendAll(o){var out=[];MONTHS.forEach(function(m){out=out.concat(spendRows(m,o));});return out;}
function incomeAll(){var out=[];MONTHS.forEach(function(m){out=out.concat(incomeRows(m));});return out;}
function incNet(rs){return sum(rs,function(r){return -r.a-(st.excl?r.lk:0);});}
function partialMonths(){return MONTHS.filter(isPartial);}
function completeMonths(){return MONTHS.filter(function(m){return !isPartial(m);});}
function mk(m){return mon(m)+(isPartial(m)?"*":"");}
function perMonth(){return MONTHS.map(function(m){return sum(spendRows(m),amt);});}

/* ---------- sections ---------- */
function renderHeader(){
  $("title").textContent="Spend report · "+D.year;
  var who=(st.me&&st.partner)?owner("me")+" + "+owner("partner")+" (combined)":st.me?owner("me"):owner("partner");
  var cost=(st.personal&&st.household)?"personal and household costs":st.personal?"personal costs only":"household costs only";
  $("subtitle").textContent=mon(MONTHS[0])+" – "+monthName(M)+" · "+who+" · "+cost+(st.excl?" · reimbursable business expenses left out":" · business expenses included");
  $("gen").textContent="Built "+D.generated_at.replace("T"," ")+" from your loaded statements";
}
function renderBanner(){
  var byAcct={},order=[];
  MONTHS.forEach(function(m){gapInfo(m).forEach(function(a){var n=acctName(a.account);if(!byAcct[n]){byAcct[n]=[];order.push(n);}byAcct[n].push(mon(m));});});
  var msg="";
  if(!D.month_over) msg+="<b>"+esc(monthName(M))+" is still in progress.</b> ";
  if(order.length){
    msg+="<b>Some months are incomplete.</b> "+order.map(function(n){return esc(n)+" has no data for "+esc(byAcct[n].join(", "));}).join("; ")+". Totals for those months are understated, so trends and averages are not like-for-like until those statements are loaded.";
  }
  $("banner").innerHTML=msg?'<div class="banner" role="status"><span aria-hidden="true">⚠</span><div>'+msg+'</div></div>':"";
}
function renderKpis(){
  var mv=perMonth(), total=sum(mv,function(v){return v;}), gross=sum(spendAll({keepReimb:true}),amt), reimb=gross-total;
  var cm=completeMonths(), basis=cm.length?cm:MONTHS, avg=sum(basis,function(m){return sum(spendRows(m),amt);})/basis.length;
  var hi=mv.indexOf(Math.max.apply(null,mv));
  var inc=incomeAll(), incC=incNet(inc), hasInc=inc.length>0, awaiting=st.me?Math.round((D.claims_totals.awaiting_dollars||0)*100):0;
  var part=partialMonths().length?" · includes partial months":"";
  var avgLbl=cm.length?"Average month: <b>"+m0(avg)+"</b> (over "+cm.length+" complete month"+(cm.length===1?"":"s")+")":"Average month: <b>"+m0(avg)+"</b> (partial data)";
  var heroSub=(st.excl&&reimb>0)?'<div class="delta">Leaves out <b>'+m0(reimb)+'</b> of reimbursable business expenses</div>':(!st.excl&&reimb>0?'<div class="delta">Includes <b>'+m0(reimb)+'</b> of business expenses</div>':'');
  var h='<div class="card hero"><div class="lbl">Net spend, '+esc(mon(MONTHS[0]))+' – '+esc(mon(M))+esc(part)+'</div><div class="val">'+m0(total)+'</div><div class="delta">'+avgLbl+'</div><div class="delta">Highest month: <b>'+esc(monthName(MONTHS[hi]))+'</b> at '+m0(mv[hi])+(isPartial(MONTHS[hi])?" (partial data)":"")+'</div>'+heroSub+'</div>';
  if(st.income){
    h+='<div class="card tile"><div class="lbl">Income</div><div class="val">'+(hasInc?m0(incC):"—")+'</div><div class="delta">'+(hasInc?(st.excl?"After reimbursements paid in your pay":"Deposits as received"):"None for this selection")+'</div></div>';
    h+='<div class="card tile"><div class="lbl">Income minus spend</div><div class="val">'+(hasInc?m0(incC-total):"—")+'</div><div class="delta">'+(hasInc?(incC-total>=0?"Left over":"Spent more than earned"):"Needs income to compare")+'</div></div>';
  }
  h+='<div class="card tile"><div class="lbl">Awaiting reimbursement</div><div class="val">'+(st.me?m0(awaiting):"—")+'</div><div class="delta">'+(st.me?(awaiting?"Business expenses not yet repaid":"Nothing outstanding"):"Applies to "+esc(owner("me")))+'</div></div>';
  $("kpis").style.setProperty("--n",st.income?3:1);
  $("kpis").innerHTML=h;
}
function renderMeter(){
  var cur=Math.max(0,sum(perMonth(),function(v){return v;})), inc=incomeAll(), incC=incNet(inc), el=$("meter");
  if(!inc.length||incC<=0){ el.innerHTML='<div class="card meter-card"><div class="lbl">Spending vs income</div><div class="delta">No income recorded for this selection, so there is nothing to compare spending with.</div></div>'; return; }
  var pct=cur/incC*100, lvl=pct>100?"crit":pct>=85?"warn":"ok", part=partialMonths().length?" · partial data":"";
  var status=lvl==="crit"?"⚠ Spending is over income":lvl==="warn"?"⚠ Close to income":"✓ Within income";
  var fill='<div class="mfill" style="width:'+Math.max(0,Math.min(100,pct))+'%"></div>', h;
  if(st.income){
    var amounts=m0(cur)+" spent of "+m0(incC)+" income"+(st.excl?" (after reimbursements)":"")+", "+mon(MONTHS[0])+" – "+mon(M);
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
  var rows=spendAll(), h="", mv=perMonth();
  /* spending by month */
  var maxI=mv.indexOf(Math.max.apply(null,mv));
  var tchart=colChart({W:720,H:240,maxBw:34,vals:mv,labelAll:true,fills:MONTHS.map(function(m){return isPartial(m)?"var(--soft)":"var(--bar)";}),
    xlabels:MONTHS.map(mk),tipT:MONTHS.map(function(m){return monthName(m)+(isPartial(m)?" (partial data)":"");}),
    tipD:MONTHS.map(function(m){return spendRows(m).length+" transactions";}),aria:"Net spend by month"});
  var incM=MONTHS.map(function(m){return incNet(incomeRows(m));});
  var ttbl=st.income?tbl(["Month","Net spend","Income","Left over","Data"],MONTHS.map(function(m,i){return [monthName(m),m2(mv[i]),m2(incM[i]),m2(incM[i]-mv[i]),isPartial(m)?"Partial":"Complete"];}),1,["Total",m2(sum(mv,function(v){return v;})),m2(sum(incM,function(v){return v;})),m2(sum(incM,function(v){return v;})-sum(mv,function(v){return v;})),""])
    :tbl(["Month","Net spend","Data"],MONTHS.map(function(m,i){return [monthName(m),m2(mv[i]),isPartial(m)?"Partial":"Complete"];}),1,["Total",m2(sum(mv,function(v){return v;})),""]);
  h+=card("trend","Spending by month",(partialMonths().length?"Grey columns and * are months with missing statements":"Net of refunds"),tchart,ttbl,"full");
  /* income by month */
  if(st.income){
    var ichart=colChart({W:720,H:200,maxBw:34,vals:incM.map(function(v){return Math.max(0,v);}),labelAll:true,fills:MONTHS.map(function(){return "var(--bar)";}),
      xlabels:MONTHS.map(function(m){return mon(m);}),tipT:MONTHS.map(monthName),tipD:MONTHS.map(function(m){return incomeRows(m).length+" deposits";}),aria:"Income by month"});
    h+=card("incm","Income by month","Deposits"+(st.excl?", after reimbursements included in your pay":""),ichart,null,"full");
  }
  /* categories */
  var cats=group(rows,function(r){return r.c||"Uncategorized";}).filter(function(c){return c.net>0;}).sort(function(a,b){return b.net-a.net;});
  var pos=sum(cats,function(c){return c.net;});
  h+=card("cat","Where the money went","Net of refunds, whole period",barsHtml(cats.map(function(c){return {label:c.k,val:c.net,tip:c.n+" transactions · "+(pos?Math.round(c.net/pos*100):0)+"% of spending · "+m0(c.net/NM)+" a month"};}),"Spending by category"),
    tbl(["Category","Amount","Share","Per month"],cats.map(function(c){return [c.k,m2(c.net),(pos?Math.round(c.net/pos*100):0)+"%",m0(c.net/NM)];}),1,["Total",m2(pos),"",m0(pos/NM)]));
  /* merchants */
  var mer=merchantAgg(rows).filter(function(c){return c.net>0;}).sort(function(a,b){return b.net-a.net;}).slice(0,12);
  h+=card("mer","Top merchants","Twelve largest: purchases minus refunds, grouped by brand",barsHtml(mer.map(function(c){return {label:c.k,val:c.net,tip:c.buyN+" purchase"+(c.buyN===1?"":"s")+" "+m0(c.buy)+(c.refN?" · "+c.refN+" refund"+(c.refN===1?"":"s")+" -"+m0(c.ref):"")};}),"Top merchants"),
    tbl(["Merchant","Net","Purchases","Refunds"],mer.map(function(c){return [c.k,m2(c.net),m2(c.buy),c.refN?"-"+m2(c.ref):"—"];}),1));
  /* category by month */
  var names={},byM={};
  MONTHS.forEach(function(m){var o={};group(spendRows(m),function(r){return r.c||"Uncategorized";}).forEach(function(g){o[g.k]=g.net;names[g.k]=1;});byM[m]=o;});
  var list=Object.keys(names).map(function(c){var t=sum(MONTHS,function(m){return byM[m][c]||0;});return {c:c,t:t};}).filter(function(x){return Math.abs(x.t)>0;}).sort(function(a,b){return b.t-a.t;});
  var head=["Category"].concat(MONTHS.map(mk),["Total","Per month"]);
  var body=list.map(function(x){return [x.c].concat(MONTHS.map(function(m){var v=byM[m][x.c]||0;return v?m0(v):"–";}),[m0(x.t),m0(x.t/NM)]);});
  var tot=["Total"].concat(MONTHS.map(function(m,i){return m0(mv[i]);}),[m0(sum(mv,function(v){return v;})),m0(sum(mv,function(v){return v;})/NM)]);
  h+=card("catm","Category by month","Net spend per category and month"+(partialMonths().length?" · * partial data":""),'<div class="cmpwrap">'+tbl(head,body,1,tot)+'</div>',null,"full");
  /* who paid */
  if(st.me&&st.partner){
    var all=spendAll({ignoreWho:true}), me=sum(all.filter(function(r){return r.p==="me";}),amt), pa=sum(all.filter(function(r){return r.p==="partner";}),amt), tt=me+pa;
    var pm=tt>0?Math.max(0,me)/tt*100:0, pp=tt>0?Math.max(0,pa)/tt*100:0;
    var seg='<div class="seg" role="img" aria-label="Share of spending by person">'+
      '<div data-t="'+esc(owner("me"))+'" data-v="'+esc(m2(me))+'" data-d="'+Math.round(pm)+'% of spending" tabindex="0" style="width:'+pm+'%;background:var(--me)">'+(pm>=16?esc(owner("me"))+" "+Math.round(pm)+"%":"")+'</div>'+
      '<div data-t="'+esc(owner("partner"))+'" data-v="'+esc(m2(pa))+'" data-d="'+Math.round(pp)+'% of spending" tabindex="0" style="width:'+pp+'%;background:var(--partner)">'+(pp>=16?esc(owner("partner"))+" "+Math.round(pp)+"%":"")+'</div></div>'+
      '<div class="legend"><span><i class="sw" style="background:var(--me)"></i>'+esc(owner("me"))+'</span><span><i class="sw" style="background:var(--partner)"></i>'+esc(owner("partner"))+'</span></div>'+
      '<div class="note">'+esc(owner("me"))+" "+m2(me)+" · "+esc(owner("partner"))+" "+m2(pa)+'. Who paid is set by the card; household costs are shared.</div>';
    h+=card("who","Who paid","Share of net spending",seg,tbl(["Person","Net spend","Share"],[[owner("me"),m2(me),Math.round(pm)+"%"],[owner("partner"),m2(pa),Math.round(pp)+"%"]],1));
  }
  /* subscriptions */
  var subs=group(rows.filter(function(r){return r.c==="Subscriptions & Digital";}),function(r){return brandOf(r);}).sort(function(a,b){return b.net-a.net;});
  var seen=function(k){var s={};rows.forEach(function(r){if(r.c==="Subscriptions & Digital"&&brandOf(r)===k)s[r.d.slice(0,7)]=1;});return Object.keys(s).length;};
  h+=card("subs","Subscriptions & digital","Cost over the period",subs.length?tbl(["Service","Total","Per month","Months seen (of "+NM+")"],subs.map(function(s){return [s.k,m2(s.net),m0(s.net/NM),String(seen(s.k))];}),1,["Total",m2(sum(subs,function(s){return s.net;})),m0(sum(subs,function(s){return s.net;})/NM),""]):'<div class="empty">No subscriptions for this selection.</div>',null);
  /* largest */
  var big=rows.filter(function(r){return r.t==="purchase"&&r.a>0;}).sort(function(a,b){return b.a-a.a;}).slice(0,10);
  h+=card("big","Largest purchases","Single purchases before any refund, biggest first",big.length?tbl(["Date","Merchant","Category","Who","Amount"],big.map(function(r){return [dayLabel(r.d),title(r.m),r.c||"Uncategorized",owner(r.p),m2(r.a)];}),4):'<div class="empty">No purchases for this selection.</div>',null);
  /* refunds by brand */
  var refs=rows.filter(function(r){return r.t==="refund"&&r.a<0;});
  var rb=merchantAgg(refs).sort(function(a,b){return b.ref-a.ref;});
  h+=card("refunds","Refunds & returns",refs.length?refs.length+" refunds · "+m0(-sum(refs,amt))+" back":"None in this period",refs.length?tbl(["Merchant","Refunds","Amount back"],rb.map(function(c){return [c.k,String(c.refN),m2(c.ref)];}),1,["Total",String(refs.length),m2(-sum(refs,amt))]):'<div class="empty">No refunds for this selection.</div>',null);
  /* fees */
  var fees=rows.filter(function(r){return r.t==="fee"||r.t==="interest";});
  var fg=group(fees,function(r){return title(r.m);}).sort(function(a,b){return b.net-a.net;});
  h+=card("fees","Fees & interest","Bank fees, card fees and interest charges",fees.length?tbl(["Item","Times","Total"],fg.map(function(g){return [g.k,String(g.n),m2(g.net)];}),1,["Total",String(fees.length),m2(sum(fees,amt))]):'<div class="empty">No fees or interest for this selection.</div>',null);
  /* income */
  if(st.income){
    var inc=incomeAll(), ig=group(inc,function(r){return title(r.m);}).sort(function(a,b){return a.net-b.net;});
    h+=card("inc","Income by source","Deposits"+(st.excl?", after reimbursements included in your pay":""),inc.length?tbl(["Source","Deposits","Income"],ig.map(function(g){var rs=inc.filter(function(r){return title(r.m)===g.k;});return [g.k,String(g.n),m2(incNet(rs))];}),1,["Total",String(inc.length),m2(incNet(inc))]):'<div class="empty">No income recorded for this selection.</div>',null);
  }
  /* reimbursements */
  if(st.me&&D.claims.length){
    var T2=D.claims_totals;
    h+=card("reimb","Reimbursable business expenses","Claims tagged to "+owner("me")+" · ages measured at "+dayLabel(D.claims_as_of)+" · awaiting "+m0(Math.round(T2.awaiting_dollars*100))+" · flagged after "+T2.overdue_after_days+" days",
      tbl(["Claim","Spent","Repaid","Awaiting","Status"],D.claims.map(function(c){
        var b=c.outstanding_cents===0?'<span class="badge ok"><span aria-hidden="true">✓</span> Settled</span>':c.overdue?'<span class="badge bad"><span aria-hidden="true">⚠</span> Overdue · '+c.age_days+' days</span>':'<span class="badge"><span aria-hidden="true">●</span> Open'+(c.age_days!=null?" · "+c.age_days+" days":"")+'</span>';
        return [c.claim_label,m2(c.claim_net_cents),m2(c.reimbursed_cents),m2(c.outstanding_cents),{html:b}];}),1),null,"full");
  }
  $("grid").innerHTML=h;
}
function renderQuality(){
  var q=D.quality, accts={}, order=[];
  MONTHS.forEach(function(m){(D.coverage[m]?D.coverage[m].accounts:[]).forEach(function(a){if(!accts[a.account]){accts[a.account]={ok:[],bad:[]};order.push(a.account);}(a.gaps.length?accts[a.account].bad:accts[a.account].ok).push(m);});});
  var h='<div class="card"><h2>About this data</h2><div class="scroll"><table><thead><tr><th>Account</th><th>Statement coverage, '+esc(mon(MONTHS[0]))+' – '+esc(mon(M))+' '+esc(D.year)+'</th></tr></thead><tbody>';
  order.forEach(function(id){var a=accts[id],s=a.bad.length?'<span class="badge bad"><span aria-hidden="true">⚠</span> Missing data in '+esc(a.bad.map(mon).join(", "))+'</span>'+(a.ok.length?' <span class="badge ok"><span aria-hidden="true">✓</span> Complete '+esc(a.ok.map(mon).join(", "))+'</span>':''):'<span class="badge ok"><span aria-hidden="true">✓</span> Complete for all months</span>'; h+='<tr><td>'+esc(acctName(id))+'</td><td>'+s+'</td></tr>';});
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

YEARLY_TEMPLATE = _BODY.replace("/*__CSS__*/", _CSS, 1).replace("/*__HELP__*/", _HELP, 1)

import { html, useState } from './ui.js';
import { shortDate, usd, usd2 } from './calc.js';

export function Sort({ app }) {
  const { state, calc, waiting, set, change, undo } = app;
  const [pick, setPick] = useState(null), [skipped, setSkipped] = useState([]), [remember, setRemember] = useState(true), [done, setDone] = useState([]), [busy, setBusy] = useState(false);
  const queue = [...waiting.filter((w) => !skipped.includes(w.merchant)), ...skipped.map((m) => waiting.find((w) => w.merchant === m)).filter(Boolean)];
  const now = queue.find((w) => w.merchant === pick) || queue[0];
  const names = state.categories.map((c) => c.name), [guess, sure] = (now && state.guesses[now.merchant]) || [], good = names.includes(guess);

  async function file(category) {
    setBusy(true);
    const ok = await change(remember ? 'merchant-category' : 'merchant-once', remember ? { merchants: [now.merchant], category } : { merchant: now.merchant, category });
    setBusy(false);
    if (!ok) return;
    setDone([{ merchant: now.merchant, category, undo: ok.undo }, ...done.filter((d) => d.merchant !== now.merchant)].slice(0, 8));
    setPick(null);
    setRemember(true);
  }
  async function back(item) {
    setBusy(true);
    if (await undo(item.undo)) { setDone(done.filter((d) => d !== item)); setPick(item.merchant); }
    setBusy(false);
  }
  return html`<div class="wrap page"><h1>${waiting.length ? `${waiting.length} ${waiting.length === 1 ? 'merchant' : 'merchants'} to sort` : 'To sort'}</h1>
    <p class="mut" style="margin:6px 0 24px">One click files every transaction from that merchant.</p>
    <div class="sorting"><div class="panel">
      ${now ? html`<div class="row apart"><h2>${now.merchant}</h2><span class="big" style="font-size:28px">${usd2(now.total)}</span></div>
        <div style="margin:12px 0 24px">${now.rows.slice(-6).reverse().map((r) => html`<div key=${r.id} class="row" style="padding:4px 0"><span style="width:110px">${shortDate(r.d)}, ${r.d.slice(0, 4)}</span><span class="r" style="width:84px">${usd2(r.a)}</span><span class="mut">${calc.accountNames[r.acct]}, ${state.labels[r.p]}</span></div>`)}
          ${now.rows.length > 6 && html`<p class="mut">and ${now.rows.length - 6} earlier</p>`}</div>
        ${good && html`<div class="row" style="margin-bottom:20px"><button class="prim huge" disabled=${busy} onClick=${() => file(guess)}>${guess}</button><span class="mut">Best guess${sure == null ? '' : `, ${Math.round(sure * 100)}% sure`}</span></div>`}
        <h3>${good ? 'Or pick another' : 'Pick a category'}</h3>
        <div class="picks">${names.filter((n) => !good || n !== guess).map((n) => html`<button class="pick" key=${n} disabled=${busy} onClick=${() => file(n)}>${n}</button>`)}</div>
        <div class="row apart" style="margin-top:24px"><label class="check"><input type="checkbox" checked=${remember} onChange=${(e) => setRemember(e.target.checked)} />Remember this merchant for future statements</label>
          ${queue.length > 1 && html`<button class="sec" disabled=${busy} onClick=${() => { setSkipped([...skipped.filter((m) => m !== now.merchant), now.merchant]); setPick(null); }}>Skip for now</button>`}</div>`
      : html`<h2>Everything is sorted</h2><p style="margin:10px 0 20px">New merchants show up here after the next statement loads.</p><button class="prim" onClick=${() => set({ view: 'overview' })}>Back to overview</button>`}
    </div>
    <aside>${queue.length > 0 && html`<h3 style="margin-bottom:8px">Waiting</h3>${queue.slice(0, 15).map((w) => html`<button class="rowb" key=${w.merchant} aria-current=${w === now ? 'true' : null} onClick=${() => setPick(w.merchant)}><span>${w.merchant}</span><span>${usd(w.total)}</span></button>`)}
      ${queue.length > 15 && html`<p class="mut">and ${queue.length - 15} more</p>`}`}
      ${done.length > 0 && html`<h3 style="margin:20px 0 8px">Just sorted</h3>${done.map((d) => html`<div class="row apart" key=${d.merchant} style="flex-wrap:nowrap;min-height:52px"><span>${d.merchant}<br /><span class="mut">${d.category}</span></span><button class="sec" disabled=${busy} onClick=${() => back(d)}>Undo</button></div>`)}`}
    </aside></div></div>`;
}

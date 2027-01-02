import { CategorySelect, html, useState } from './ui.js';
import { MONTHS, UNSORTED, category, compare, daysIn, day, key, monthName, shortDate, shortMonth, sum, usd, usd2 } from './calc.js';

export function YearHero({ app }) {
  const { calc, keep, ui, set } = app;
  const rows = calc.inYear(ui.year).filter(keep), bill = (r) => calc.isBill(r);
  const per = MONTHS.map((_, i) => {
    const ym = key(ui.year, i + 1), r = rows.filter((x) => x.d.startsWith(ym)), f = sum(r.filter(bill));
    return { ym, loaded: !!calc.byMonth[ym], bills: f, every: sum(r) - f };
  });
  const top = Math.max(1, ...per.map((p) => Math.max(0, p.bills) + Math.max(0, p.every)));
  const bills = per.reduce((t, p) => t + p.bills, 0), every = per.reduce((t, p) => t + p.every, 0);
  const tall = (v) => `--part:${Math.max(0.01, Math.max(0, v) / top).toFixed(4)}`, note = calc.yearNote(ui.year);
  return html`<div class="wrap hero">
    <div class="total"><h1>${calc.yearTitle(ui.year)}</h1><div class="big">${usd(bills + every)}</div>
      <div class="key"><i></i>${usd(every)} everyday</div><div class="key"><i class="bill"></i>${usd(bills)} fixed bills</div>
      ${note && html`<button class="link note" onClick=${() => set({ view: 'settings', tab: 'statements' })}>${note}</button>`}</div>
    <div class="months" role="group" aria-label=${`Months of ${ui.year}, choose one to see it below`}>
      ${per.map((p) => html`<button key=${p.ym} class="mcol" disabled=${!p.loaded} aria-pressed=${p.ym === ui.month ? 'true' : 'false'}
        aria-label=${`${monthName(p.ym)}${p.loaded ? ' ' + usd(p.bills + p.every) : ', nothing loaded'}`} onClick=${() => set({ month: p.ym })}>
        ${p.loaded && html`<span class="amt">${usd(p.bills + p.every)}</span><i style=${tall(p.every)}></i><i class="bill" style=${tall(p.bills)}></i>`}
        <span class="name">${shortMonth(p.ym)}</span></button>`)}
    </div></div>`;
}

export function Overview({ app }) {
  const { calc, keep, ui, set, open, state } = app, ym = ui.month;
  if (!ym) {
    const other = calc.years.find((y) => calc.latest(y));
    return html`<div class="wrap page"><div class="panel"><h2>Nothing is loaded for ${ui.year} yet</h2>
      <p class="mut">The first ${ui.year} statement fills this page.</p>
      ${other ? html`<button class="prim" onClick=${() => app.goYear(other)}>Show ${other}</button>`
        : html`<button class="prim" onClick=${() => set({ view: 'settings', tab: 'statements' })}>Add statements</button>`}</div></div>`;
  }
  const rows = (calc.byMonth[ym] || []).filter(keep), total = sum(rows), info = state.months[ym];
  const gaps = calc.gaps(ym), complete = !!info?.over && !gaps.length, based = calc.usualMonths(ym);
  const running = ym === state.today.slice(0, 7);
  const missing = gaps.map((g) => g.text).join('. ');
  return html`<div class="wrap page">
    <div class="monthhead"><div><h2>${monthName(ym)}${running ? ' so far' : ''}</h2>
      <div class="sum"><span class="big">${usd(total)}</span><span>${compare(total, calc.usual(ym, keep), complete)}</span></div></div>
      <div class="notices">
        ${app.waiting.length > 0 && html`<button class="link noprint" onClick=${() => set({ view: 'sort' })}>${app.waiting.length} ${app.waiting.length === 1 ? 'merchant' : 'merchants'} to sort</button>`}
        ${missing && html`<button class="link" onClick=${() => set({ view: 'settings', tab: 'statements' })}>${missing}, so ${monthName(ym)} is understated</button>`}
        ${based.partial && based.months.length > 0 && html`<span class="mut">Usual is a rough guide here: the months behind it are missing statements</span>`}
      </div></div>
    <div class="two"><${Pace} app=${app} /><${Where} app=${app} complete=${complete} /></div></div>`;
}

const LEFT = 52, RIGHT = 540, TOP = 20, BASE = 270;

function Pace({ app }) {
  const { calc, keep, ui, open, state } = app, ym = ui.month, [hover, setHover] = useState(null), [shown, setShown] = useState(false);
  const everyday = (r) => keep(r) && !calc.isBill(r), p = calc.pace(ym, everyday), n = daysIn(ym), name = monthName(ym);
  const most = Math.max(10000, ...p.current, ...(p.usual || [])), step = [2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000, 1000000].find((s) => most / s <= 4) || most / 4;
  const top = Math.ceil(most / step) * step, low = Math.min(0, ...p.current);
  const X = (d) => LEFT + ((d - 1) / (n - 1)) * (RIGHT - LEFT), Y = (v) => BASE - ((v - low) / (top - low)) * (BASE - TOP);
  const path = (list) => list.map((v, i) => `${i ? 'L' : 'M'}${X(i + 1).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
  const last = p.through, at = Math.min(hover || last, last), value = p.current[at - 1] ?? 0;
  const dayAt = (e) => { const b = e.currentTarget.getBoundingClientRect(); return Math.max(1, Math.min(last, Math.round(((((e.clientX - b.left) / b.width) * 620 - LEFT) / (RIGHT - LEFT)) * (n - 1)) + 1)); };
  const grid = []; for (let v = 0; v <= top; v += step) grid.push(v);
  // Names at the line ends, moved apart when the lines end close together.
  const endNow = Y(p.current[last - 1] ?? 0), endUsual = p.usual ? Y(p.usual[n - 1]) : 0, atEdge = last > n - 5;
  const close = atEdge && p.usual && Math.abs(endNow - endUsual) < 16, up = endNow <= endUsual;
  const bills = (calc.byMonth[ym] || []).filter((r) => keep(r) && calc.isBill(r)), billTotal = sum(bills);
  const billUsual = calc.usual(ym, (r) => keep(r) && calc.isBill(r)), diff = billTotal - billUsual;
  const byCategory = [...new Set(bills.map(category))].map((c) => [c, sum(bills.filter((r) => category(r) === c))]).sort((a, b) => b[1] - a[1]);
  return html`<section class="panel"><h3>Everyday spending, day by day</h3>
    <p class="mut">By ${shortMonth(ym)} ${at}: ${usd(value)}${p.usual ? `, usual ${usd(p.usual[at - 1])}` : ''}.<span class="noprint"> Click a day to see what was bought.</span></p>
    <svg class="pace" viewBox="0 0 620 300" role="img" aria-label=${`${name} everyday spending reached ${usd(p.current[last - 1] ?? 0)} by day ${last}${p.usual ? `. Usual is ${usd(p.usual[last - 1] ?? 0)}` : ''}.`}
      onMouseMove=${(e) => setHover(dayAt(e))} onMouseLeave=${() => setHover(null)} onClick=${(e) => last && open({ m: ym, d: dayAt(e), everyday: true })}>
      ${grid.map((v) => html`<g key=${v}><line x1=${LEFT} x2=${RIGHT} y1=${Y(v)} y2=${Y(v)} stroke="#DFE7E3" /><text x=${LEFT - 8} y=${Y(v) + 4} text-anchor="end">${usd(v)}</text></g>`)}
      ${[1, 7, 14, 21, 28].map((d) => html`<text key=${d} x=${X(d)} y="292" text-anchor="middle">${shortMonth(ym)} ${d}</text>`)}
      ${p.usual && html`<path d=${path(p.usual)} fill="none" stroke="#7C9188" stroke-width="2" stroke-dasharray="5 5" /><text x=${RIGHT + 8} y=${(close ? (up ? endUsual + 10 : endUsual - 6) : endUsual) + 4}>Usual</text>`}
      <path d=${path(p.current)} fill="none" stroke="#0E4638" stroke-width="3" stroke-linejoin="round" />
      ${hover && html`<line x1=${X(at)} x2=${X(at)} y1="12" y2=${BASE} stroke="#14261F" opacity=".5" />`}
      ${last > 0 && html`<circle cx=${X(at)} cy=${Y(value)} r="6" fill="#0E4638" stroke="#fff" stroke-width="2" />
        <text x=${atEdge ? RIGHT + 8 : X(last)} y=${atEdge ? (close ? (up ? endNow - 6 : endNow + 10) : endNow) + 4 : endNow - 14} text-anchor=${atEdge ? 'start' : 'middle'} style="fill:#14261F;font-weight:650">${atEdge ? shortMonth(ym) : name}</text>`}
    </svg>
    <div class="bills"><button class="rowb" aria-expanded=${shown ? 'true' : 'false'} onClick=${() => setShown(!shown)}><span class="b">Fixed bills</span>
      <span>${usd(billTotal)} <span class="mut">${billUsual === null ? '' : Math.abs(diff) < 2500 ? 'about usual' : `${usd(Math.abs(diff))} ${diff > 0 ? 'over' : 'under'} usual`}</span></span></button>
      <div class=${shown ? '' : 'closed'}>${byCategory.map(([c, a]) => html`<button class="rowb" key=${c} onClick=${() => open({ m: ym, c })}><span>${c}</span><span>${usd(a)}</span></button>`)}</div></div>
  </section>`;
}

function Where({ app, complete }) {
  const { calc, keep, ui, open, set, state } = app, ym = ui.month, rows = (calc.byMonth[ym] || []).filter((r) => keep(r) && !calc.isBill(r));
  const names = [...state.categories.filter((c) => !c.bill).map((c) => c.name), UNSORTED];
  const list = names.map((c) => ({ c, a: sum(rows.filter((r) => category(r) === c)), u: c === UNSORTED ? null : calc.usual(ym, (r) => keep(r) && category(r) === c) }))
    .filter((x) => Math.abs(x.a) >= 50 || (x.u || 0) >= 50).sort((a, b) => b.a - a.a);
  const most = Math.max(1, ...list.map((x) => Math.max(x.a, x.u || 0))), pct = (v) => (Math.max(0, v) / most) * 97;
  const known = list.some((x) => x.u !== null);
  return html`<section class="panel"><h3>Where it went</h3>
    <p class="mut">${known ? `The mark on each bar is your usual${complete ? '' : ' for the days loaded'}. Orange is the part above it.` : 'Everyday spending by category.'}</p>
    ${list.map(({ c, a, u }) => {
      const d = a - (u || 0), within = u === null ? a : Math.min(a, u), near = Math.abs(d) < 1000;
      return html`<button class="cat" key=${c} onClick=${() => (c === UNSORTED ? set({ view: 'sort' }) : open({ m: ym, c }))}>
        <span>${c}</span><span class="track"><i style=${`width:${pct(within)}%${a > within ? ';border-radius:4px 0 0 4px' : ''}`}></i>
          ${a > within && html`<i class="more" style=${`left:${pct(within)}%;width:${pct(a - Math.max(0, within))}%`}></i>`}
          ${u !== null && html`<i class="usual" style=${`left:${pct(u)}%`}></i>`}</span>
        <span class="r b">${usd(a)}</span>
        <span class=${`r ${u === null || near ? 'mut' : d > 0 ? 'over' : 'under'}`}>${u === null ? '' : near ? 'usual' : `${usd(Math.abs(d))} ${d > 0 ? 'over' : 'under'}`}</span></button>`;
    })}
    ${!list.length && html`<p>No everyday spending for this selection.</p>`}</section>`;
}

// What is behind a number: year, month, day, category or merchant, down to the transactions.
export function Drill({ app }) {
  const { calc, keep, ui, open, state, change } = app, D = ui.drill, [all, setAll] = useState(false), [editing, setEditing] = useState(null);
  const match = (r) => keep(r) && (!D.c || category(r) === D.c) && (!D.n || r.n === D.n) && (!D.everyday || !calc.isBill(r));
  const year = calc.inYear(ui.year).filter(match), rows = year.filter((r) => (!D.m || r.d.startsWith(D.m)) && (!D.d || day(r) === D.d));
  const months = calc.loaded.filter((m) => m.startsWith(ui.year)), per = months.map((m) => sum(year.filter((r) => r.d.startsWith(m)))), top = Math.max(1, ...per);
  const total = sum(rows), by = {};
  for (const r of rows) by[r.n] = (by[r.n] || 0) + r.a;
  const crumbs = [[ui.year, { ...D, m: null, d: null, everyday: null }]];
  if (D.m) crumbs.push([monthName(D.m), { ...D, d: null, everyday: null }]);
  if (D.n && D.c) crumbs.push([D.c, { m: D.m, c: D.c }]);
  const same = D.n ? state.rows.filter((r) => r.n === D.n && (r.t === 'purchase' || r.t === 'refund')) : [];
  const names = [...new Set(same.map((r) => r.m))], followed = same.find((r) => r.s !== 'manual') || same[0];
  const sorted = rows.slice().sort((a, b) => b.d.localeCompare(a.d) || b.id - a.id), list = all ? sorted : sorted.slice(0, 40);
  const info = D.m && state.months[D.m], whole = info?.over && !calc.gaps(D.m).length;
  const gapMonths = D.m ? [] : months.filter((m) => calc.gaps(m).length);
  return html`<div class="row apart"><div class="row">${crumbs.map(([t, d]) => html`<button class="link" key=${t} onClick=${() => open(d)}>${t}</button>`)}</div><button class="sec" onClick=${() => open(null)}>Close</button></div>
    <h2>${D.n || D.c || (D.d ? `${monthName(D.m)} ${D.d}` : 'All spending')}</h2>
    <div class="sum"><span class="big">${usd(total)}</span><span>${D.d ? 'everyday spending' : D.m ? compare(total, calc.usual(D.m, match), whole) : `in ${calc.yearTitle(ui.year)}`}</span></div>
    ${gapMonths.length > 0 && html`<p class="mut" style="margin:-8px 0 20px">Statements are missing in ${gapMonths.map(shortMonth).join(', ')}, so the real total is higher.</p>`}
    <div class=${`minis ${D.m ? 'picked' : ''}`} role="group" aria-label="By month">${months.map((m, i) => html`<button key=${m} aria-pressed=${D.m === m ? 'true' : 'false'} aria-label=${`${monthName(m)} ${usd(per[i])}`}
      onClick=${() => open({ ...D, m, d: null, everyday: null })}><i style=${`height:${Math.max(2, (Math.max(0, per[i]) / top) * 92)}px`}></i>${shortMonth(m)}</button>`)}</div>
    ${D.n && same.length > 0 && html`<label class="stack" style="margin-bottom:20px">Category for this merchant
      <${CategoryPick} app=${app} value=${followed.c} pick=${(c) => change('merchant-category', { merchants: names, category: c }, `${D.n} is now ${c}`).then((ok) => ok && open({ ...D, c: null }))} />
      <span class="mut">For all its purchases, past and future${names.length > 1 ? `. Covers ${names.length} names on your statements` : ''}.</span></label>`}
    ${!D.n && html`<h3>Merchants</h3>${Object.entries(by).sort((a, b) => b[1] - a[1]).slice(0, all ? undefined : 8).map(([n, a]) => html`<button class="rowb" key=${n} onClick=${() => open({ ...D, n })}><span>${n}</span><span class="b">${usd(a)}</span></button>`)}`}
    <h3 style="margin:18px 0 4px">${rows.length} ${rows.length === 1 ? 'transaction' : 'transactions'}</h3>
    ${list.map((r) => html`<div key=${r.id}><div class="tx"><span class="when">${shortDate(r.d)}</span>
      <span class="what">${r.n}<small>${calc.accountNames[r.acct]}, ${state.labels[r.p]}${r.z ? ', business trip' : ''}${D.c ? '' : `, ${category(r)}`}${r.s === 'manual' ? ' (only this one)' : ''}</small>
        ${(r.t === 'purchase' || r.t === 'refund') && html`<button class="link" style="font-size:13px;min-height:24px" aria-expanded=${editing === r.id ? 'true' : 'false'} onClick=${() => setEditing(editing === r.id ? null : r.id)}>Change only this one</button>`}</span>
      <span>${usd2(r.a)}</span></div>
      ${editing === r.id && html`<div style="padding:8px 0 12px"><${CategoryPick} app=${app} value=${r.s === 'manual' ? r.c : ''} empty="Same as the merchant"
        pick=${(c) => change('transaction-category', { ids: [r.id], category: c }, c ? `This one is now ${c}` : 'This one follows the merchant again').then(() => setEditing(null))} /></div>`}</div>`)}
    ${sorted.length > list.length && html`<button class="sec" style="margin-top:12px" onClick=${() => setAll(true)}>Show all ${sorted.length}</button>`}`;
}

const CategoryPick = ({ app, ...rest }) => html`<${CategorySelect} label="Category" categories=${app.state.categories} ...${rest} />`;

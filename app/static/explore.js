import { Segments, html, useState } from './ui.js';
import { UNSORTED, category, monthName, shortMonth, sum, usd } from './calc.js';

const DIFF = [['d2', 'Well under usual'], ['d1', 'Under'], ['z', 'About usual'], ['u1', 'Over'], ['u2', 'Well over usual']];
const SIZE = [['a0', 'Nothing'], ['a1', 'Under $50'], ['a2', '$50 to $200'], ['a3', '$200 to $600'], ['a4', 'Over $600']];

const byDiff = (a, u) => {
  const d = a - u;
  if (Math.abs(d) < 2000 || Math.abs(d) < u * 0.15) return 'z';
  const far = Math.abs(d) > Math.max(10000, u * 0.5);
  return d > 0 ? (far ? 'u2' : 'u1') : far ? 'd2' : 'd1';
};
const bySize = (a) => (a < 100 ? 'a0' : a < 5000 ? 'a1' : a < 20000 ? 'a2' : a < 60000 ? 'a3' : 'a4');

export function Explore({ app }) {
  const { calc, keep, ui, open, state } = app, [by, setBy] = useState('category'), [mode, setMode] = useState('usual'), [q, setQ] = useState(''), [all, setAll] = useState(false);
  const months = calc.loaded.filter((m) => m.startsWith(ui.year)), rows = calc.inYear(ui.year).filter(keep);
  const find = q.trim().toLowerCase(), merchants = by === 'merchant' || !!find, of = merchants ? (r) => r.n : category;
  let groups = new Map();
  for (const r of rows) if (!find || `${r.n} ${r.m}`.toLowerCase().includes(find)) groups.set(of(r), [...(groups.get(of(r)) || []), r]);
  groups = [...groups].map(([k, r]) => ({ k, r, total: sum(r) })).sort((a, b) => b.total - a.total);
  const list = all ? groups : groups.slice(0, 20), partial = months.filter((m) => calc.gaps(m).length);
  if (!months.length) return html`<div class="wrap page"><h1>Spending map</h1><p>Nothing is loaded for ${ui.year} yet.</p></div>`;
  return html`<div class="wrap page">
    <div class="row apart" style="margin-bottom:20px"><div><h1>Spending map</h1><p class="mut noprint">Every month at a glance. Click any square for the merchants and transactions behind it.</p></div>
      <div class="row noprint"><${Segments} label="Rows" value=${by} pick=${setBy} options=${[['category', 'Category'], ['merchant', 'Merchant']]} />
        <${Segments} label="Color" value=${mode} pick=${setMode} options=${[['usual', 'Compared to usual'], ['amount', 'Amount']]} />
        <label><span class="sr">Find a merchant</span><input class="fld" type="search" placeholder="Find a merchant" value=${q} onInput=${(e) => setQ(e.target.value)} /></label></div></div>
    <div class="panel scroll"><table class="map"><thead><tr><th scope="col" style="width:18%"><span class="sr">${merchants ? 'Merchant' : 'Category'}</span></th>
      ${months.map((m) => html`<th scope="col" class="r" key=${m}>${shortMonth(m)}${partial.includes(m) ? '*' : ''}</th>`)}<th scope="col" class="r">${ui.year}</th></tr></thead>
      <tbody>${list.map(({ k, r, total }) => html`<tr key=${k}><th scope="row"><button onClick=${() => open(merchants ? { n: k } : { c: k })}>${k}</button></th>
        ${months.map((m) => {
          const a = sum(r.filter((x) => x.d.startsWith(m))), u = mode === 'usual' && k !== UNSORTED ? calc.usual(m, (x) => keep(x) && of(x) === k) : null;
          return html`<td key=${m}><button class=${`cell ${mode === 'amount' ? bySize(a) : u === null ? 'z' : byDiff(a, u)}`} aria-label=${`${k}, ${monthName(m)}, ${usd(a)}`}
            onClick=${() => open(merchants ? { m, n: k } : { m, c: k })}>${Math.abs(a) < 50 ? '' : usd(a)}</button></td>`;
        })}<td class="r b">${usd(total)}</td></tr>`)}</tbody></table>
      ${!list.length && html`<p>${find ? `No merchant in ${ui.year} matches “${q.trim()}”.` : 'No spending for this selection.'}</p>`}
      <div class="legend">${(mode === 'amount' ? SIZE : DIFF).map(([c, t]) => html`<span key=${c}><i class=${c}></i>${t}</span>`)}</div>
      ${partial.length > 0 && html`<p class="mut" style="margin-top:12px;max-width:none">* Statements are missing, so these months are understated. Usual counts only the days loaded.</p>`}
      ${groups.length > list.length && html`<button class="sec noprint" style="margin-top:14px" onClick=${() => setAll(true)}>Show all ${groups.length}</button>`}
    </div></div>`;
}

import { CategorySelect, Segments, html, useRef, useState } from './ui.js';
import { post } from './ui.js';
import { MONTHS, key, monthName, shortDate } from './calc.js';

const TABS = [['merchants', 'Merchants'], ['rules', 'Rules'], ['categories', 'Categories'], ['people', 'People and cards'], ['statements', 'Statements']];

export function Settings({ app }) {
  const Tab = { merchants: Merchants, rules: Rules, categories: Categories, people: People, statements: Statements }[app.ui.tab] || Merchants;
  return html`<div class="wrap page"><h1 style="margin-bottom:18px">Settings</h1>
    <div style="margin-bottom:20px"><${Segments} label="Settings sections" value=${app.ui.tab} options=${TABS} pick=${(tab) => app.set({ tab })} /></div><${Tab} app=${app} /></div>`;
}

const sortable = (r) => r.t === 'purchase' || r.t === 'refund';

function Merchants({ app }) {
  const { state, change } = app, [q, setQ] = useState(''), [by, setBy] = useState('all'), [limit, setLimit] = useState(100);
  const groups = new Map();
  for (const r of state.rows) if (sortable(r) && r.c) groups.set(r.m, [...(groups.get(r.m) || []), r]);
  const find = q.trim().toLowerCase();
  const list = [...groups].map(([m, rows]) => {
    const follow = rows.find((r) => r.s !== 'manual');
    return { m, name: rows[0].n, n: rows.length, c: (follow || rows[0]).c, by: state.saved[m] === 'user' ? 'you' : state.saved[m] ? 'model' : follow ? 'rule' : 'one' };
  }).filter((x) => (by === 'all' || x.by === by) && (!find || `${x.m} ${x.name}`.toLowerCase().includes(find))).sort((a, b) => a.m.localeCompare(b.m));
  const label = { you: 'You', model: 'Model', rule: 'Rule', one: 'You, one at a time' };
  return html`<div class="panel scroll"><div class="row apart" style="margin-bottom:14px"><p class="mut" style="max-width:62ch">A category change applies to past and future purchases. Your own answers always win over the model and the rules.</p>
    <div class="row"><${Segments} label="Set by" value=${by} pick=${setBy} options=${[['all', 'All'], ['you', 'You'], ['model', 'Model'], ['rule', 'Rules']]} />
      <label><span class="sr">Search merchants</span><input class="fld" type="search" placeholder="Search merchants" value=${q} onInput=${(e) => setQ(e.target.value)} /></label></div></div>
    <table style="min-width:900px"><thead><tr><th scope="col" style="width:26%">On the statement</th><th scope="col" style="width:24%">Shown as</th><th scope="col" style="width:23%">Category</th><th scope="col">Set by</th><th scope="col" class="r">Times</th><th scope="col"><span class="sr">Saved answer</span></th></tr></thead>
    <tbody>${list.slice(0, limit).map((x) => html`<tr key=${x.m}><td>${x.m}</td>
      <td><input class="fld wide" aria-label=${`Shown as, ${x.m}`} value=${x.name} maxlength="60" onKeyDown=${(e) => e.key === 'Enter' && e.target.blur()}
        onChange=${(e) => { const name = e.target.value.trim(); if (name !== x.name) change('merchant-name', { merchants: [x.m], name }, name ? `Shown as ${name}` : 'Back to the usual name'); }} /></td>
      <td><${CategorySelect} label=${`Category, ${x.m}`} categories=${state.categories} value=${x.c} pick=${(c) => change('merchant-category', { merchants: [x.m], category: c }, `${x.name} is now ${c}`)} /></td>
      <td>${label[x.by]}</td><td class="r">${x.n}</td>
      <td class="r">${state.saved[x.m] && html`<button class="sec small" aria-label=${`Forget the saved category for ${x.m}`} onClick=${() => change('merchant-forget', { merchants: [x.m] }, `The saved category for ${x.name} is removed`)}>Forget</button>`}</td></tr>`)}</tbody></table>
    ${!list.length && html`<p style="margin-top:14px">No merchants match.</p>`}
    ${list.length > limit && html`<button class="sec" style="margin-top:14px" onClick=${() => setLimit(limit + 200)}>Show more, ${list.length - limit} left</button>`}</div>`;
}

function Rules({ app }) {
  const { state, change } = app, [text, setText] = useState(''), [category, setCategory] = useState(''), [q, setQ] = useState('');
  const clean = text.trim().replace(/\s+/g, ' ').toUpperCase(), hits = clean.length > 1 ? state.rows.filter((r) => sortable(r) && r.m.includes(clean)) : [];
  const names = [...new Set(hits.map((r) => r.n))], kept = new Set(hits.filter((r) => state.saved[r.m]).map((r) => r.m)).size;
  const rules = state.rules.map((r, index) => ({ ...r, index })).filter((r) => !q.trim() || `${r.match} ${r.category}`.toLowerCase().includes(q.trim().toLowerCase()));
  const move = (r, what) => change('rule-change', { do: what, index: r.index, match: r.match }, what === 'remove' ? 'Rule removed' : '');
  const add = async (e) => { e.preventDefault(); if (await change('rule-add', { text: clean, category }, 'Rule added at the top')) setText(''); };
  return html`<div class="panel"><p class="mut">Rules sort any merchant whose name contains the text. The first match wins, so order matters. Saved merchants win over rules.</p>
    <form class="row" style="align-items:flex-end" onSubmit=${add}><label class="stack">Name contains<input class="fld" value=${text} onInput=${(e) => setText(e.target.value)} /></label>
      <label class="stack">Category<${CategorySelect} label="Category for the new rule" wide=${false} categories=${state.categories} value=${category} pick=${setCategory} /></label>
      <button class="prim" disabled=${clean.length < 2 || !category}>Add rule</button></form>
    <p style="margin:8px 0 20px;min-height:22px">${clean.length < 2 ? 'Type part of a name to see what the rule would match.' : !hits.length ? 'Matches nothing yet.'
      : `Matches ${hits.length} transactions from ${names.slice(0, 3).join(', ')}${names.length > 3 ? ` and ${names.length - 3} more` : ''}.${kept ? ` ${kept} of these merchants ${kept === 1 ? 'has' : 'have'} a saved category that stays.` : ''}`}</p>
    <label><span class="sr">Search rules</span><input class="fld" type="search" placeholder="Search rules" value=${q} onInput=${(e) => setQ(e.target.value)} /></label>
    <div class="scroll"><table style="min-width:640px;margin-top:10px"><thead><tr><th scope="col" style="width:8%">Order</th><th scope="col" style="width:34%">Name contains</th><th scope="col">Category</th><th scope="col"><span class="sr">Change</span></th></tr></thead>
    <tbody>${rules.map((r) => html`<tr key=${`${r.index}${r.match}`}><td>${r.index + 1}</td><td class="b">${r.match}${r.type && html`<br /><span class="mut" style="font-weight:400">also counts as ${r.type.replace('_', ' ')}</span>`}</td><td>${r.category}</td>
      <td class="r" style="white-space:nowrap">${r.index > 0 && html`<button class="sec small" aria-label=${`Move ${r.match} to the top`} onClick=${() => move(r, 'top')}>To top</button> <button class="sec small" aria-label=${`Move ${r.match} up`} onClick=${() => move(r, 'up')}>Up</button> `}
        <button class="sec small" aria-label=${`Remove ${r.match}`} onClick=${() => move(r, 'remove')}>Remove</button></td></tr>`)}</tbody></table></div></div>`;
}

const Categories = ({ app: { state, change } }) => html`<div class="panel scroll"><p class="mut">Fixed bills are kept apart on the overview, so the mortgage does not hide everything else.</p>
  <table style="min-width:560px"><thead><tr><th scope="col" style="width:40%">Category</th><th scope="col" style="width:30%">Group</th><th scope="col">Counts as</th></tr></thead>
  <tbody>${state.categories.map((c) => html`<tr key=${c.name}><td>${c.name}</td><td><select class="fld" aria-label=${`Group, ${c.name}`} value=${c.bill ? 'bill' : 'every'}
    onChange=${(e) => change('category-bill', { category: c.name, bill: e.target.value === 'bill' }, `${c.name} is now ${e.target.value === 'bill' ? 'a fixed bill' : 'everyday spending'}`)}>
    <option value="every">Everyday</option><option value="bill">Fixed bill</option></select></td><td>${c.household ? 'Household' : 'Personal'}</td></tr>`)}</tbody></table></div>`;

function People({ app: { state, change } }) {
  const name = Object.fromEntries(state.accounts.map((a) => [a.id, a])), count = {};
  for (const c of state.cards) count[c.account] = (count[c.account] || 0) + 1;
  return html`<div class="panel scroll"><p class="mut">Each card belongs to one person. That decides who a purchase is counted for, also for what is already loaded.</p>
    <div class="row" style="margin-bottom:20px">${['me', 'partner'].map((p) => html`<label class="stack" key=${p}>${p === 'me' ? 'Your name' : 'Partner’s name'}<input class="fld" maxlength="30" value=${state.labels[p]}
      onKeyDown=${(e) => e.key === 'Enter' && e.target.blur()} onChange=${(e) => e.target.value.trim() && change('person-label', { person: p, label: e.target.value }, 'Name saved')} /></label>`)}</div>
    <table style="min-width:560px"><thead><tr><th scope="col" style="width:40%">Card or account</th><th scope="col" style="width:30%">Used by</th><th scope="col">Statements loaded</th></tr></thead>
    <tbody>${state.cards.map((c) => html`<tr key=${c.account + c.last4}><td>${name[c.account].name}${count[c.account] > 1 && c.last4 ? `, card ending ${c.last4}` : ''}</td>
      <td><select class="fld" aria-label=${`Used by, ${name[c.account].name} ${c.last4 || ''}`} value=${c.person} onChange=${(e) => change('card-owner', { ...c, person: e.target.value }, 'Saved')}>
        ${['me', 'partner'].map((p) => html`<option key=${p} value=${p}>${state.labels[p]}</option>`)}</select></td>
      <td>${name[c.account].through ? `To ${shortDate(name[c.account].through)}, ${name[c.account].through.slice(0, 4)}` : 'None'}</td></tr>`)}</tbody></table></div>`;
}

const OUTCOME = { ingested: 'loaded', skipped: 'already loaded', failed_reconciliation: 'refused, its totals do not add up', failed_to_parse: 'refused, it could not be read', unrecognized: 'not a supported statement',
  would_lose_tags: 'not loaded, it would drop categories or claims you set by hand', error: 'not loaded, something else went wrong' };

function Statements({ app }) {
  const { state, calc, ui } = app, [over, setOver] = useState(false), [added, setAdded] = useState([]), input = useRef();
  async function add(files) {
    for (const f of files) {
      let text;
      try {
        const r = await post(`/api/statements?name=${encodeURIComponent(f.name)}`, f);
        text = { saved: 'added', already_loaded: 'is already loaded', already_there: 'is already in the statements folder' }[r.outcome];
      } catch (e) { text = `not added: ${e.message}`; }
      setAdded((list) => [...list, { name: f.name, text }]);
    }
    app.reload();
  }
  const run = state.last_run, loaded = run ? run.files.filter((f) => f.outcome === 'ingested').length : 0, problems = run ? run.files.filter((f) => !['ingested', 'skipped'].includes(f.outcome)) : [];
  const months = MONTHS.map((_, i) => key(ui.year, i + 1)).filter((m) => state.months[m]);
  return html`<div class="panel scroll">
    <div class=${`drop ${over ? 'on' : ''}`} onDragOver=${(e) => { e.preventDefault(); setOver(true); }} onDragLeave=${() => setOver(false)} onDrop=${(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
      <div class="b">Drop statements here</div><p class="mut" style="margin:4px 0 14px">PDF or CSV. They are saved to your statements folder and analyzed on their own, as they are today.</p>
      <input class="sr" type="file" multiple accept=".pdf,.csv" tabindex="-1" aria-hidden="true" ref=${input} onChange=${(e) => { add([...e.target.files]); e.target.value = ''; }} />
      <button class="sec" onClick=${() => input.current.click()}>Choose files</button></div>
    ${added.length > 0 && html`<div role="status" style="margin-bottom:20px">${added.map((a, i) => html`<p key=${i}><span class="b">${a.name}</span> ${a.text}</p>`)}</div>`}
    ${!state.watcher && html`<p class="warn" style="margin-bottom:20px">The folder watcher is not running, so new files wait. Start it with <code>python3 scripts/watch_statements.py install</code>, or ask tms-steward to analyze the statements.</p>`}
    <div class="row apart" style="margin-bottom:10px"><h2 style="font-size:18px">What is loaded for ${ui.year}</h2>
      <label class="row">Year <select class="fld" value=${ui.year} onChange=${(e) => app.goYear(e.target.value)}>${calc.years.map((y) => html`<option key=${y} value=${y}>${y}</option>`)}</select></label></div>
    ${months.length ? html`<table style="min-width:720px"><thead><tr><th scope="col" style="width:16%">Account</th>${months.map((m) => html`<th scope="col" key=${m}>${monthName(m).slice(0, 3)}</th>`)}</tr></thead>
      <tbody>${state.accounts.map((a) => html`<tr key=${a.id}><td>${a.name}</td>${months.map((m) => {
        const gaps = state.months[m].accounts[a.id] || [], gap = calc.gaps(m).find((g) => g.account === a.id), from = gaps.length === 1 && +gaps[0][0].slice(8);
        return html`<td key=${m} style="padding:3px"><span class=${`chip ${!gap ? 'full' : gap.whole ? 'none' : 'part'}`} title=${gap ? gap.text : 'Every day is loaded'}>${!gap ? 'Full' : gap.whole ? 'None' : from > 1 && +gaps[0][1].slice(8) === calc.coverage(m).days[a.id].length - 1 ? `To ${from - 1}` : 'Gaps'}</span></td>`;
      })}</tr>`)}</tbody></table>` : html`<p>Nothing is loaded for ${ui.year} yet.</p>`}
    <p style="margin-top:18px">${run ? `Last run: ${shortDate(run.started_at.slice(0, 10))}, ${run.finished_at ? `${loaded} ${loaded === 1 ? 'file' : 'files'} loaded` : run.status === 'interrupted' ? 'interrupted' : 'still loading'}, ${app.waiting.length} ${app.waiting.length === 1 ? 'merchant' : 'merchants'} left to sort.` : 'No run is recorded yet.'}</p>
    ${problems.map((f, i) => html`<p key=${i}><span class="b">${f.filename}</span>: ${OUTCOME[f.outcome] || 'not loaded'}</p>`)}
    ${run?.still_refused.length > 0 && html`<p>Refused earlier and still waiting for you: ${run.still_refused.join(', ')}</p>`}
    ${state.future_rows > 0 && html`<p>${state.future_rows} ${state.future_rows === 1 ? 'transaction is' : 'transactions are'} dated after today and left out of every total.</p>`}</div>`;
}

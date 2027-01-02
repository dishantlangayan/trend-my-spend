import { Segments, Side, get, html, post, render, useEffect, useMemo, useRef, useState } from './ui.js';
import { build, filter, monthName, shortDate, unsorted } from './calc.js';
import { Drill, Overview, YearHero } from './overview.js';
import { Explore } from './explore.js';
import { Sort } from './sort.js';
import { Settings } from './settings.js';
import { Ask } from './ask.js';

const VIEWS = [['overview', 'Overview'], ['explore', 'Explore'], ['sort', 'To sort'], ['settings', 'Settings']];
const REFRESH_MS = 5000;

// The address holds the screen, so that reload and the back button work: #overview/2026-10 or #settings/2026-10/rules
function fromAddress() {
  const [view, when, tab] = location.hash.slice(1).split('/');
  return { view: VIEWS.some(([v]) => v === view) ? view : 'overview', when: /^\d{4}(-\d{2})?$/.test(when) ? when : '', tab: tab || 'merchants' };
}

function App() {
  const [state, setState] = useState(null), [problem, setProblem] = useState(''), [toast, setToast] = useState(null), version = useRef('');
  const start = fromAddress();
  const [ui, setUi] = useState({ view: start.view, tab: start.tab, year: start.when.slice(0, 4), month: start.when.length > 4 ? start.when : '', who: 'both', cost: 'all', business: false, drill: null, ask: false });
  const calc = useMemo(() => state && build(state), [state]);

  const reload = async () => {
    try {
      const s = await get('/api/state');
      version.current = s.version;
      setState(s);
      setProblem('');
      return true;
    } catch (e) { setProblem(e instanceof TypeError ? 'The app is not running. Start it again with python3 app.' : e.message); return false; }
  };
  useEffect(() => {
    reload();
    const t = setInterval(async () => {  // a statement run or the steward may change the data meanwhile
      if (document.hidden) return;
      try { if ((await get('/api/version')).version !== version.current) reload(); else setProblem(''); } catch { setProblem('The app is not running. Start it again with python3 app.'); }
    }, REFRESH_MS);
    const back = () => { const a = fromAddress(); setUi((u) => ({ ...u, view: a.view, tab: a.tab, year: a.when.slice(0, 4) || u.year, month: a.when.length > 4 ? a.when : '', drill: null })); };
    addEventListener('popstate', back);
    return () => { clearInterval(t); removeEventListener('popstate', back); };
  }, []);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 8000); return () => clearTimeout(t); }, [toast]);

  // The year and month on screen always exist: the newest with data unless one was chosen.
  let shown = ui;
  if (calc) {
    const year = calc.years.includes(ui.year) ? ui.year : calc.startYear;
    shown = { ...ui, year, month: ui.month.startsWith(year) && calc.byMonth[ui.month] ? ui.month : calc.latest(year) || '' };
  }
  const address = `#${shown.view}/${shown.month || shown.year}${shown.view === 'settings' ? `/${shown.tab}` : ''}`;
  useEffect(() => {
    if (!calc) return;
    document.title = `TrendMySpend ${shown.view === 'overview' ? shown.month || shown.year : shown.year}`;  // also the suggested name of the PDF
    if (location.hash !== address) history[location.hash ? 'pushState' : 'replaceState'](null, '', address);
  }, [address, !calc]);

  if (!calc) return html`<p class="wrap loading">${problem || 'Loading your spending…'}</p>`;
  const set = (next) => { setUi((u) => ({ ...u, year: shown.year, month: shown.month, drill: null, ...next })); if (next.view) scrollTo(0, 0); };
  async function change(action, body, said) {
    try {
      const done = await post(`/api/change/${action}`, body);
      await reload();
      if (said) setToast({ text: said, undo: done.undo });
      return done;
    } catch (e) { setToast({ text: e.message }); return null; }
  }
  const undo = (what) => change('undo', { undo: what });
  const app = { state, calc, ui: shown, set, change, undo, reload, waiting: unsorted(state), keep: filter(shown),
    open: (drill) => setUi((u) => ({ ...u, year: shown.year, month: shown.month, drill, ask: false })), goYear: (year) => set({ year, month: '' }) };
  const spending = shown.view === 'overview' || shown.view === 'explore', { labels } = state;
  const said = [shown.who === 'both' ? `${labels.me} and ${labels.partner}` : labels[shown.who], shown.cost === 'all' ? 'all costs' : `${shown.cost} costs only`, `business trips ${shown.business ? 'included' : 'left out'}`].join(', ');
  return html`<div class=${shown.view === 'explore' ? 'mappage' : ''}><div class="band">
      <div class="wrap bar noprint"><div class="big">TrendMySpend</div>
        <nav aria-label="Main">${VIEWS.map(([v, t]) => html`<button class="navb" key=${v} aria-current=${v === shown.view ? 'page' : null} onClick=${() => set({ view: v })}>${t}${v === 'sort' && app.waiting.length > 0 && html`<span class="pill">${app.waiting.length}</span>`}</button>`)}</nav>
        ${spending && html`<button class="navb line" onClick=${() => print()}>Print or save PDF</button>`}
        <button class="navb line" onClick=${() => setUi((u) => ({ ...u, ask: true, drill: null }))}>Ask a question</button></div>
      ${spending && html`<div class="wrap filters noprint">
        <label class="year">Year<select value=${shown.year} onChange=${(e) => app.goYear(e.target.value)}>${calc.years.map((y) => html`<option key=${y} value=${y}>${y}</option>`)}</select></label>
        <${Segments} label="Who paid" value=${shown.who} pick=${(who) => set({ who })} options=${[['both', 'Both'], ['me', labels.me], ['partner', labels.partner]]} />
        <${Segments} label="Kind of cost" value=${shown.cost} pick=${(cost) => set({ cost })} options=${[['all', 'All'], ['personal', 'Personal'], ['household', 'Household']]} />
        <label class="check"><input type="checkbox" checked=${shown.business} onChange=${(e) => set({ business: e.target.checked })} />Include business trips</label></div>
      <div class="wrap printonly"><div class="printhead"><span class="big" style="font-size:20px">TrendMySpend ${shown.view === 'overview' && shown.month ? `${monthName(shown.month)} ` : ''}${shown.year}</span><span>${said}. Printed ${shortDate(state.today)}, ${state.today.slice(0, 4)}</span></div></div>`}
      ${shown.view === 'overview' && html`<${YearHero} app=${app} />`}</div>
    ${problem && html`<div class="wrap noprint" style="padding-top:16px"><p class="warn" role="alert">${problem}</p></div>`}
    <main>${shown.view === 'overview' ? html`<${Overview} app=${app} />` : shown.view === 'explore' ? html`<${Explore} app=${app} />` : shown.view === 'sort' ? html`<${Sort} app=${app} />` : html`<${Settings} app=${app} />`}</main>
    ${shown.drill && html`<${Side} label="Details" close=${() => app.open(null)}><${Drill} key=${JSON.stringify(shown.drill)} app=${app} /><//>`}
    ${shown.ask && html`<${Ask} app=${app} close=${() => setUi((u) => ({ ...u, ask: false }))} />`}
    ${toast && html`<div class="toast" role="status"><span>${toast.text}</span>${toast.undo && html`<button onClick=${() => { const w = toast.undo; setToast(null); undo(w); }}>Undo</button>`}</div>`}</div>`;
}

const root = document.getElementById('app');
root.textContent = '';
render(html`<${App} />`, root);

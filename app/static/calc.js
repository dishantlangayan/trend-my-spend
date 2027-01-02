// Figures behind the screens. No page code here, so that the tests can run it in Node. Amounts are cents.
export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export const UNSORTED = 'Not sorted yet';
const USUAL_MONTHS = 6;

export const usd = (c) => (Math.round(c / 100) < 0 ? '-' : '') + '$' + Math.abs(Math.round(c / 100)).toLocaleString('en-CA');
export const usd2 = (c) => (c < 0 ? '-' : '') + '$' + (Math.abs(c) / 100).toLocaleString('en-CA', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const sum = (rows) => rows.reduce((t, r) => t + r.a, 0);
export const median = (list) => {
  const s = list.slice().sort((a, b) => a - b), n = s.length;
  return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 0;
};
export const key = (year, month) => `${year}-${String(month).padStart(2, '0')}`;
export const daysIn = (ym) => new Date(+ym.slice(0, 4), +ym.slice(5, 7), 0).getDate();
export const day = (row) => +row.d.slice(8);
export const monthName = (ym) => MONTHS[+ym.slice(5, 7) - 1];
export const shortMonth = (ym) => monthName(ym).slice(0, 3);
export const shortDate = (iso) => `${shortMonth(iso)} ${+iso.slice(8)}`;
export const category = (row) => row.c || UNSORTED;
const ordinal = (ym) => +ym.slice(0, 4) * 12 + +ym.slice(5, 7);

export function build(state) {
  const byMonth = {};
  for (const r of state.rows) (byMonth[r.d.slice(0, 7)] ||= []).push(r);
  const loaded = Object.keys(byMonth).sort();
  const bills = new Set(state.categories.filter((c) => c.bill).map((c) => c.name));
  const accountNames = Object.fromEntries(state.accounts.map((a) => [a.id, a.name]));
  const covered = {};

  // Which days of a month each account has statement data for.
  function coverage(ym) {
    if (covered[ym]) return covered[ym];
    const info = state.months[ym] || { accounts: {}, through: 0 }, n = daysIn(ym), days = {};
    for (const [account, gaps] of Object.entries(info.accounts)) {
      days[account] = Array.from({ length: n + 1 }, (_, d) => d > 0 && d <= info.through && !gaps.some(([a, b]) => d >= +a.slice(8) && d <= +b.slice(8)));
    }
    const lastRow = Math.max(0, ...(byMonth[ym] || []).map(day));
    return (covered[ym] = { days, through: Math.max(info.through, lastRow) });
  }

  // The months "usual" is taken from: the full months closest to this one, earlier ones first.
  function usualMonths(ym) {
    const near = (list) => list.filter((m) => m !== ym).sort((a, b) =>
      Math.abs(ordinal(a) - ordinal(ym)) - Math.abs(ordinal(b) - ordinal(ym)) || ordinal(a) - ordinal(b)).slice(0, USUAL_MONTHS);
    const full = near(loaded.filter((m) => state.months[m]?.full));
    if (full.length > 1) return { months: full, partial: false };
    const over = near(loaded.filter((m) => state.months[m]?.over));
    return { months: over.length > 1 ? over : [], partial: true };
  }

  // Usual spending for the same accounts and days that are loaded for this month, so that both sides compare like for like.
  function usual(ym, keep) {
    const { months } = usualMonths(ym);
    if (!months.length) return null;
    const { days, through } = coverage(ym), n = daysIn(ym);
    const counts = (r) => { const d = Math.min(day(r), n); return d <= through && (days[r.acct] ? days[r.acct][d] : false); };
    return median(months.map((m) => sum(byMonth[m].filter((r) => keep(r) && counts(r)))));
  }

  // Running totals by day. After the last loaded day the usual line goes on with every account, to show what is still to come.
  function pace(ym, keep) {
    const { days, through } = coverage(ym), n = daysIn(ym), { months } = usualMonths(ym);
    const running = (rows, counts) => {
      const per = Array(n + 1).fill(0);
      for (const r of rows) { const d = Math.min(day(r), n); if (keep(r) && counts(r, d)) per[d] += r.a; }
      let t = 0;
      return per.slice(1).map((v) => (t += v));
    };
    const lines = months.map((m) => running(byMonth[m], (r, d) => d > through || (days[r.acct] && days[r.acct][d])));
    return { through, current: running(byMonth[ym] || [], () => true).slice(0, through),
      usual: lines.length ? Array.from({ length: n }, (_, i) => median(lines.map((l) => l[i]))) : null };
  }

  function gaps(ym) {
    const info = state.months[ym];
    if (!info) return [];
    return Object.entries(info.accounts).filter(([, g]) => g.length).map(([account, g]) => {
      const whole = g.length === 1 && +g[0][0].slice(8) === 1 && !coverage(ym).days[account].some(Boolean);
      return { account, name: accountNames[account], gaps: g, whole,
        text: whole ? `${accountNames[account]} has no statement for ${monthName(ym)}`
          : `${accountNames[account]} is missing ${g.map(([a, b]) => (a === b ? shortDate(a) : `${shortDate(a)} to ${+b.slice(8)}`)).join(' and ')}` };
    });
  }

  const years = [...new Set([...loaded.map((m) => m.slice(0, 4)), state.today.slice(0, 4)])].sort().reverse();
  const latest = (year) => loaded.filter((m) => m.startsWith(year)).pop();
  const startYear = loaded.length ? loaded[loaded.length - 1].slice(0, 4) : state.today.slice(0, 4);

  const yearTitle = (year) => (year === state.today.slice(0, 4) ? `${year} so far` : year);

  // What keeps a year from being complete, in one line, or nothing.
  function yearNote(year) {
    const months = loaded.filter((m) => m.startsWith(year));
    if (!months.length) return '';
    const first = months[0], last = months[months.length - 1], partial = months.filter((m) => gaps(m).length).map(shortMonth);
    const ends = year !== state.today.slice(0, 4) && !last.endsWith('-12');
    return [!first.endsWith('-01') && `Starts in ${monthName(first)}`, ends && `ends in ${monthName(last)}`, partial.length && `statements missing in ${partial.join(', ')}`]
      .filter(Boolean).join(', ').replace(/^./, (c) => c.toUpperCase());
  }

  return { state, byMonth, loaded, bills, accountNames, years, startYear, latest, coverage, usualMonths, usual, pace, gaps, yearTitle, yearNote,
    isBill: (r) => bills.has(r.c), inYear: (year) => state.rows.filter((r) => r.d.startsWith(year)) };
}

export const filter = (f) => (r) => (f.who === 'both' || r.p === f.who) && (f.cost === 'all' || r.b === f.cost) && (f.business || !r.z);

export function compare(amount, usual, complete) {
  if (usual === null) return 'No usual yet: two other months are needed';
  const by = complete ? 'usual' : 'usual for the days loaded', d = amount - usual;
  return Math.abs(d) < 1000 ? `About ${by}` : `${usd(Math.abs(d))} ${d > 0 ? 'more' : 'less'} than ${by}`;
}

// What is waiting, largest first, across all years.
export function unsorted(state) {
  const by = new Map();
  for (const r of state.rows) {
    if (r.c || (r.t !== 'purchase' && r.t !== 'refund')) continue;
    if (!by.has(r.m)) by.set(r.m, []);
    by.get(r.m).push(r);
  }
  return [...by].map(([merchant, rows]) => ({ merchant, rows, total: sum(rows) })).sort((a, b) => Math.abs(b.total) - Math.abs(a.total));
}

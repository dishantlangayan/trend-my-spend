import { Side, get, html, post, send, useEffect, useRef, useState } from './ui.js';
import { monthName, shortMonth } from './calc.js';

// The small part of Markdown that answers use. It builds elements and never inserts HTML, so an answer cannot carry code.
const inline = (t) => t.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((p) => (/^\*\*.+\*\*$/.test(p) ? html`<strong>${p.slice(2, -2)}</strong>` : /^`.+`$/.test(p) ? html`<code>${p.slice(1, -1)}</code>` : p));
const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

export function Markdown({ text }) {
  const out = [], lines = text.split('\n');
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (l.trim().startsWith('|') && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1] || '')) {
      const head = cells(l), rows = []; i += 2;
      while (i < lines.length && lines[i].trim().startsWith('|')) rows.push(cells(lines[i++]));
      const num = head.map((_, c) => rows.length > 0 && rows.every((r) => !r[c] || /^[*\s]*[-+]?\$?[-\d,.]+%?[*\s]*$/.test(r[c])));
      out.push(html`<div class="scroll"><table><thead><tr>${head.map((c, j) => html`<th class=${num[j] ? 'r' : ''}>${inline(c)}</th>`)}</tr></thead><tbody>${rows.map((r) => html`<tr>${head.map((_, j) => html`<td class=${num[j] ? 'r' : ''}>${inline(r[j] || '')}</td>`)}</tr>`)}</tbody></table></div>`);
    } else if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const ordered = /^\s*\d+\./.test(l), items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ''));
      const body = items.map((t) => html`<li>${inline(t)}</li>`);
      out.push(ordered ? html`<ol>${body}</ol>` : html`<ul>${body}</ul>`);
    } else if (/^#{1,6}\s/.test(l)) { out.push(html`<p class="b">${inline(l.replace(/^#+\s*/, ''))}</p>`); i++; } else {
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^\s*([-*]|\d+\.)\s+|^#{1,6}\s|^\s*\|/.test(lines[i])) para.push(lines[i++]);
      if (!para.length) para.push(lines[i++]);
      out.push(html`<p>${inline(para.join(' '))}</p>`);
    }
  }
  return out;
}

const STATUS = {
  off: 'SAM Desktop is not running. Open it to ask questions. Everything else here works without it.',
  missing: 'SAM is running, but the tms-analyst agent is not deployed there.',
  can_write: 'The analyst deployed in SAM can still change your data. To make it read-only, run scripts/render_sam.py and deploy the SAM configuration again.',
};

export function Ask({ app, close }) {
  const { ui, state, calc } = app, [chat, setChat] = useState(null), [text, setText] = useState(''), [answer, setAnswer] = useState(null), end = useRef(), open = useRef(true);
  const load = async () => {
    const c = await get('/api/chat').catch(() => ({ messages: [], analyst: 'off', busy: false }));
    if (open.current) setChat(c);
    return c;
  };
  useEffect(() => { load(); return () => { open.current = false; }; }, []);
  useEffect(() => {  // the panel was closed while SAM was answering: wait for that answer
    if (!chat?.busy || answer !== null) return;
    const t = setTimeout(load, 2000);
    return () => clearTimeout(t);
  }, [chat]);
  useEffect(() => end.current?.scrollIntoView({ block: 'end' }), [chat, answer]);
  const people = ui.who === 'both' ? '' : `, paid by ${state.labels[ui.who]}`, costs = ui.cost === 'all' ? '' : `, ${ui.cost} costs`;
  const period = ui.month ? `${monthName(ui.month)} ${ui.year}` : ui.year, looking = `${period}${people}${costs}`;
  const screen = `${ui.month || ui.year}, who ${ui.who}, costs ${ui.cost === 'all' ? 'both' : ui.cost}, business trips ${ui.business ? 'included' : 'left out'}`;

  async function ask(question) {
    if (!question.trim() || answer !== null) return;
    setChat((c) => ({ ...c, messages: [...c.messages, { who: 'you', text: question.trim() }] }));
    setText('');
    setAnswer('');
    let problem = '';
    try {
      const r = await send('/api/chat/ask', { question, screen });
      if (!r.ok) throw new Error((await r.json()).error);
      const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
      for (let rest = ''; ;) {
        const { value, done } = await reader.read();
        if (done) break;
        const parts = (rest + value).split('\n');
        rest = parts.pop();
        for (const p of parts) { const e = JSON.parse(p); if (e.text !== undefined) setAnswer(e.text); if (e.error) problem = e.error; }
      }
    } catch (e) { problem = e.message; }
    const c = await load();
    if (problem && !c.messages.at(-1)?.problem) setChat({ ...c, messages: [...c.messages, { who: 'sam', text: '', problem }] });
    setAnswer(null);
  }
  const waiting = answer !== null || chat?.busy, month = ui.month && monthName(ui.month);
  const ideas = month ? [`What changed most in ${month} ${ui.year} compared with the month before?`, `How much went to dining in ${ui.year}, by month?`, `What were the largest purchases in ${month} ${ui.year}?`] : [];
  return html`<${Side} label="Ask a question" close=${close} kind="chat">
    <div class="row apart"><h2 style="margin:0;font-size:24px">Ask about your spending</h2><button class="sec" onClick=${close}>Close</button></div>
    <p class="mut" style="margin-top:6px">Looking at ${looking}. Answers come from your SAM analyst, whose language model sees the merchants and amounts it looks up.</p>
    ${chat && STATUS[chat.analyst] && html`<p class="warn" style="margin-top:14px">${STATUS[chat.analyst]}</p>`}
    <div class="talk" aria-live="polite">${chat?.messages.map((m, i) => (m.who === 'you' ? html`<div class="you" key=${i}>${m.text}</div>` : html`<div class="sam" key=${i}><${Markdown} text=${m.text} />${m.problem && html`<p class="mut">${m.problem}</p>`}</div>`))}
      ${waiting && html`<div class="sam">${answer ? html`<${Markdown} text=${answer} />` : html`<p class="mut">Looking it up…</p>`}</div>`}
      ${chat && !chat.messages.length && !waiting && html`<div style="display:grid;gap:8px">${ideas.map((q) => html`<button class="sec" key=${q} style="padding-top:8px;padding-bottom:8px" onClick=${() => ask(q)}>${q}</button>`)}</div>`}
      <div ref=${end}></div></div>
    <form class="row" style="flex-wrap:nowrap;gap:8px" onSubmit=${(e) => { e.preventDefault(); ask(text); }}><label style="flex:1 1 auto;min-width:0"><span class="sr">Your question</span><input class="fld wide" value=${text} placeholder="Type a question" maxlength="4000" onInput=${(e) => setText(e.target.value)} /></label>
      ${waiting ? html`<button class="sec" type="button" onClick=${() => post('/api/chat/stop').catch(() => {})}>Stop</button>` : html`<button class="prim" disabled=${!text.trim()}>Ask</button>`}</form>
    ${chat?.messages.length > 0 && !waiting && html`<button class="link" style="margin-top:10px;align-self:start" onClick=${async () => { await post('/api/chat/clear').catch(() => {}); load(); }}>Start over</button>`}
  <//>`;
}

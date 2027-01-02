// Shared pieces: the template tag, requests to the local server, and small controls.
import { html, render, useEffect, useMemo, useRef, useState } from './vendor/htm-preact.js';

export { html, render, useEffect, useMemo, useRef, useState };

export async function get(path) {
  return read(await fetch(path));
}

export function send(path, body) {
  const raw = body instanceof Blob;
  return fetch(path, { method: 'POST', headers: { 'X-TrendMySpend': '1', 'Content-Type': raw ? 'application/octet-stream' : 'application/json' },
    body: raw ? body : JSON.stringify(body ?? {}) });
}

export const post = async (path, body) => read(await send(path, body));

async function read(response) {
  const value = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(value.error || 'That did not work. Try again.');
  return value;
}

export const Segments = ({ label, options, value, pick }) => html`<div class="seg" role="group" aria-label=${label}>
  ${options.map(([v, text]) => html`<button key=${v} aria-pressed=${v === value ? 'true' : 'false'} onClick=${() => pick(v)}>${text}</button>`)}</div>`;

export const CategorySelect = ({ label, categories, value, pick, empty, wide = true }) => html`<select class=${wide ? 'fld wide' : 'fld'} aria-label=${label}
  value=${value || ''} onChange=${(e) => pick(e.target.value)}>
  ${(empty || !value) && html`<option value="" disabled=${!empty}>${empty || 'Choose a category'}</option>`}
  ${categories.map((c) => html`<option key=${c.name} value=${c.name}>${c.name}</option>`)}</select>`;

// A panel over the right side. Takes the focus when it opens, closes on Escape.
export function Side({ label, close, children, kind = '' }) {
  const box = useRef();
  useEffect(() => {
    const back = document.activeElement;
    box.current.focus();
    const esc = (e) => e.key === 'Escape' && close();
    addEventListener('keydown', esc);
    return () => { removeEventListener('keydown', esc); back?.isConnected && back.focus(); };
  }, []);
  return html`<aside class=${`side ${kind}`} aria-label=${label} tabindex="-1" ref=${box}>${children}</aside>`;
}

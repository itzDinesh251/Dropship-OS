"""Behavioural checks of the dashboard's vanilla JS (needs node; skipped if absent).

Static pytest can't see JS breakage — entities in <script> and a missing
`pick()` both shipped because the script only failed in the browser. These
tests run the real _SCRIPT against a minimal fake DOM in node.
"""

import shutil
import subprocess

import pytest

from trendscout.web import _SCRIPT

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not available")

HARNESS = r"""
const src = require('fs').readFileSync(0, 'utf8');
function mkEl(tag, attrs) {
  const el = {
    tag, hidden: false, children: [], dataset: attrs && attrs.dataset || {},
    parentElement: null,
    classList: {
      _s: new Set((attrs && attrs.cls || '').split(' ').filter(Boolean)),
      toggle(c, on) { on ? this._s.add(c) : this._s.delete(c); },
      contains(c) { return this._s.has(c); },
    },
    get className() { return [...this.classList._s].join(' '); },
    set textContent(v) { this._t = v; }, get textContent() { return this._t || ''; },
    appendChild(c) { this.children.push(c); c.parentElement = this; },
    prepend() {}, remove() {}, scrollIntoView() {},
    setAttribute() {}, getAttribute() { return null; },
    querySelectorAll(sel) {
      const out = [];
      const want = sel.split(',').map(s => s.trim());
      const walk = (e) => {
        for (const c of e.children) {
          const cls = [...c.classList._s];
          const match = want.some(w =>
            (w.startsWith('.') && cls.includes(w.slice(1))) ||
            (w === '.gcard,[data-role=report]' && (cls.includes('gcard') || c.dataset.role === 'report')));
          if (match) out.push(c);
          walk(c);
        }
      };
      walk(this);
      return out;
    },
  };
  if (attrs && attrs.cls) attrs.cls.split(' ').filter(Boolean).forEach(c => el.classList._s.add(c));
  return el;
}
const byId = {};
global.window = { addEventListener: () => {}, __gsrc: '' };
global.document = {
  getElementById: (id) => byId[id] || null,
  createElement: (t) => mkEl(t),
  querySelectorAll: (sel) => byId['__root'].querySelectorAll(sel),
  body: mkEl('body'),
};
eval(src);

// build: panel with 3 cards (2 tiktok, 1 reddit) + empty hint + tabs
const root = mkEl('div'); byId['__root'] = root;
const grid = mkEl('div', { cls: 'dgrid' }); byId['discPanelGrid'] = grid; root.appendChild(grid);
const c1 = mkEl('div', { cls: 'gcard', dataset: { source: 'tiktok' } });
const c2 = mkEl('div', { cls: 'gcard', dataset: { source: 'tiktok' } });
const c3 = mkEl('div', { cls: 'gcard', dataset: { source: 'reddit' } });
grid.appendChild(c1); grid.appendChild(c2); grid.appendChild(c3);
const pe = mkEl('p'); pe.hidden = true; byId['pEmpty'] = pe; root.appendChild(pe);
const btnT = mkEl('button', { cls: 'tab on' }); const btnR = mkEl('button', { cls: 'tab' });
const tabs = mkEl('div'); tabs.appendChild(btnT); tabs.appendChild(btnR); root.appendChild(tabs);

// 1. pick toggles active class
pick(btnR);
if (!btnR.classList.contains('on') || btnT.classList.contains('on')) throw 'pick failed';

// 2. pSrc filters by source, toggles empty hint
pSrc(btnT, 'tiktok');
if (c1.hidden || c2.hidden || !c3.hidden) throw 'pSrc tiktok filter failed';
if (!pe.hidden) throw 'pEmpty must stay hidden while tiktok cards are visible';
pSrc(btnR, 'reddit');
if (!c1.hidden || !c2.hidden || c3.hidden) throw 'pSrc reddit filter failed';
if (!pe.hidden) throw 'pEmpty should hide when a card is visible';
pSrc(btnT, 'meta-ads');
if (!(c1.hidden && c2.hidden && c3.hidden)) throw 'pSrc empty-source filter failed';
if (pe.hidden) throw 'pEmpty must show when no cards match the tab';

// 3. pSrc report mode hides the card grid
const rep = mkEl('div', { dataset: { role: 'report' } }); rep.hidden = true;
byId['discPanelReport'] = rep; root.appendChild(rep);
pSrc(btnR, 'report');
if (!grid.hidden || rep.hidden) throw 'pSrc report mode failed';

console.log('JS BEHAVIOUR OK');
"""
result = subprocess.run([NODE, "-e", HARNESS], input=_SCRIPT, capture_output=True, text=True)
assert result.returncode == 0, result.stderr
assert "JS BEHAVIOUR OK" in result.stdout


def test_script_has_no_html_entities_and_pick_defined():
    assert "&#" not in _SCRIPT  # entities in <script> are never decoded -> parse error
    assert "function pick(" in _SCRIPT

(() => {
  const $ = s => document.querySelector(s), q = $('#q'), found = $('#found'), page = $('#page'), menu = $('#menu'), toc = $('#toc');
  menu.onclick = () => menu.setAttribute('aria-expanded', toc.classList.toggle('open'));
  const now = $('.toc ul [aria-current]'), side = $('aside');
  if (now && getComputedStyle(side).position === 'sticky') side.scrollTop = now.offsetTop - innerHeight / 2;
  toc.addEventListener('click', e => { if (e.target.closest('a')) { toc.classList.remove('open'); menu.setAttribute('aria-expanded', false); } });

  // Ticked checklist items stay ticked in this browser
  const KEY = 'micron-manual-checks';
  let ticks = {};
  try { ticks = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
  // Tied to the wording, so a tick never moves to a different item when the manual changes
  document.querySelectorAll('.check input').forEach(b => {
    const k = location.pathname + '|' + b.nextElementSibling.textContent;
    b.checked = !!ticks[k];
    b.onchange = () => { if (b.checked) ticks[k] = 1; else delete ticks[k]; try { localStorage.setItem(KEY, JSON.stringify(ticks)); } catch {} };
  });

  // Search
  let data, wait;
  const plain = s => s.toLowerCase().replace(/×/g, 'x').replace(/[‘’]/g, "'");
  const tidy = s => plain(s).replace(/(\d) *x *(\d)/g, '$1x$2');
  const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  async function load() {
    const r = await fetch('/Micron/manual/search.json');
    if (!r.ok) throw 0;
    return (await r.json()).map(([url, title, letter, chapter, text, labels]) => ({url, title, letter, chapter, text, labels, t: tidy(title), b: tidy(text + ' ' + labels)}));
  }
  function snippet(d, words) {
    let text = d.text; const has = s => words.some(w => plain(s).includes(w.split(/(?<=\d)x(?=\d)/)[0]));
    if (!has(text) && d.labels) text = 'Diagram: ' + d.labels;
    const low = plain(text); let at = Math.min(...words.map(w => { const i = low.indexOf(w.split(/(?<=\d)x(?=\d)/)[0]); return i < 0 ? 1e9 : i; }));
    if (at === 1e9) at = 0;
    const from = at > 60 ? text.indexOf(' ', at - 50) + 1 : 0;
    let s = esc((from ? '… ' : '') + text.slice(from, from + 190) + (text.length > from + 190 ? '…' : ''));
    const re = words.map(w => esc(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/(?<=\d)x(?=\d)/g, ' *[x×] *')).join('|');
    return s.replace(new RegExp('(?![^&]*;)(' + re + ')', 'gi'), '<mark>$1</mark>');
  }
  async function run() {
    const v = q.value.trim(), words = tidy(v).split(/\s+/).filter(Boolean);
    if (v.length < 2) { found.hidden = true; page.hidden = false; return; }
    try { data = data || await load(); } catch { found.innerHTML = '<h1>Search isn’t available</h1><p>The search file didn’t load. Check your connection and try again.</p>'; found.hidden = false; page.hidden = true; return; }
    if (v !== q.value.trim()) return;
    const phrase = words.join(' ');
    const hits = data.map((d, i) => {
      if (!words.every(w => d.t.includes(w) || d.b.includes(w))) return null;
      return {d, i, s: words.filter(w => d.t.includes(w)).length * 3 + (d.t.includes(phrase) ? 4 : 0) + (d.b.includes(phrase) ? 2 : 0)};
    }).filter(Boolean).sort((a, b) => b.s - a.s || a.i - b.i);
    const some = hits.slice(0, 40);
    found.innerHTML = hits.length
      ? `<h1>${hits.length} ${hits.length === 1 ? 'step' : 'steps'} for “${esc(v)}”</h1><ol>` + some.map(({d}) => `<li><a href="${d.url}">${esc(d.title)}</a> <small>${d.letter} ${esc(d.chapter)}, page ${d.url.split('#p')[1]}</small><p>${snippet(d, words)}</p></li>`).join('') + '</ol>' + (hits.length > 40 ? '<p>Showing the first 40. Add another word to narrow it down.</p>' : '')
      : `<h1>Nothing for “${esc(v)}”</h1><p>Try fewer words, a screw size like M3 x 8, or part of a file name.</p>`;
    found.hidden = false; page.hidden = true; scrollTo(0, 0);
  }
  q.oninput = () => { clearTimeout(wait); wait = setTimeout(run, 120); };
  q.onkeydown = e => { if (e.key === 'Escape') { q.value = ''; run(); } };
  found.onclick = e => { if (e.target.closest('a')) { q.value = ''; found.hidden = true; page.hidden = false; } };
  document.addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); } });
})();

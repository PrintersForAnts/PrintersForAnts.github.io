// Gallery: search, type and sort, kept in the address so links and Back work.
const grid = document.querySelector('.grid');
if (grid) {
  const cards = [...grid.children], q = document.getElementById('q'), sort = document.getElementById('sort');
  const cats = [...document.querySelectorAll('.cats button')], p = new URLSearchParams(location.search);
  let cat = p.get('type') || '', by = p.get('by') || '';
  q.value = p.get('q') || ''; sort.value = p.get('sort') === 'name' ? 'name' : 'new';
  if (!cats.some(b => b.dataset.cat === cat)) cat = '';
  const show = () => {
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean); let n = 0;
    for (const c of cards) {
      const ok = (!cat || c.dataset.cat === cat) && (!by || c.dataset.by === by) && words.every(w => c.dataset.find.includes(w));
      c.hidden = !ok; n += ok;
    }
    cats.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.cat === cat)));
    const count = document.getElementById('count');
    count.textContent = `${n} mod${n === 1 ? '' : 's'}${by ? ` by ${by}. ` : ''}`;
    if (by) { const a = document.createElement('button'); a.className = 'link'; a.type = 'button'; a.textContent = 'Show everyone'; a.onclick = () => { by = ''; show(); }; count.append(a); }
    document.getElementById('nothing').hidden = n > 0;
    const u = new URLSearchParams();
    if (q.value.trim()) u.set('q', q.value.trim()); if (cat) u.set('type', cat); if (by) u.set('by', by); if (sort.value !== 'new') u.set('sort', sort.value);
    history.replaceState(null, '', location.pathname + (u.size ? '?' + u : ''));
  };
  const order = () => {
    cards.sort((a, b) => sort.value === 'name' ? a.dataset.title.localeCompare(b.dataset.title) : b.dataset.date.localeCompare(a.dataset.date) || a.dataset.title.localeCompare(b.dataset.title));
    grid.append(...cards);
  };
  q.oninput = show; sort.onchange = () => { order(); show(); };
  q.form.onsubmit = e => e.preventDefault();
  cats.forEach(b => b.onclick = () => { cat = b.dataset.cat; show(); });
  document.getElementById('clear').onclick = () => { q.value = cat = by = ''; show(); q.focus(); };
  order(); show();
}

// Mod pages: downloads and the 3D viewer.
const save = (blob, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); };
const get = async u => { const r = await fetch(u); if (!r.ok) throw Error(r.status); return new Uint8Array(await r.arrayBuffer()); };
const table = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
const crc = d => { let c = -1; for (let i = 0; i < d.length; i++) c = table[(c ^ d[i]) & 255] ^ (c >>> 8); return (c ^ -1) >>> 0; };
function zip(files) { // files: [name, bytes], stored without compression
  const parts = [], dir = []; let at = 0;
  for (const [name, data] of files) {
    const n = new TextEncoder().encode(name), sum = crc(data);
    const head = (sig, extra) => { const v = new DataView(new ArrayBuffer(extra ? 46 : 30)); let o = 0; const s = x => { v.setUint16(o, x, true); o += 2; }, l = x => { v.setUint32(o, x, true); o += 4; };
      l(sig); if (extra) s(20); s(20); s(0x800); s(0); s(0); s(0x21); l(sum); l(data.length); l(data.length); s(n.length); s(0); if (extra) { s(0); s(0); s(0); l(0); l(at); } return v.buffer; };
    dir.push(head(0x02014b50, true), n); parts.push(head(0x04034b50), n, data); at += 30 + n.length + data.length;
  }
  const size = dir.reduce((t, b) => t + b.byteLength, 0), e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
  return new Blob([...parts, ...dir, e.buffer], { type: 'application/zip' });
}
const say = document.querySelector('.say');
document.querySelectorAll('[data-zip]').forEach(b => b.onclick = async () => {
  const list = JSON.parse(b.dataset.files), out = Array(list.length); let next = 0, done = 0; b.disabled = true;
  say.textContent = `Getting file 1 of ${list.length}`;
  try {
    await Promise.all(Array.from({ length: 4 }, async () => { while (next < list.length) { const i = next++; out[i] = [list[i][0], await get(list[i][1])]; done++; say.textContent = `Got ${done} of ${list.length} files`; } }));
    save(zip(out), `${b.dataset.zip}.zip`); say.textContent = 'Downloaded.';
  } catch { say.textContent = "The download didn't finish. Try again, or get the files one at a time below."; }
  b.disabled = false;
});
document.querySelectorAll('.get').forEach(a => a.onclick = async e => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault(); if (a.dataset.busy) return; a.dataset.busy = 1; const t = a.textContent; a.textContent = 'Downloading';
  try { save(new Blob([await get(a.href)]), a.dataset.file); a.textContent = t; } catch { location.href = a.href; a.textContent = t; }
  delete a.dataset.busy;
});
let box, stop;
document.querySelectorAll('.see').forEach(b => b.onclick = async () => {
  if (!box) {
    box = document.createElement('dialog');
    box.innerHTML = '<div class="bar"><b></b><button type="button">Close</button></div><div class="view"><canvas></canvas><p></p></div><p class="tip">Drag to turn it, scroll or pinch to zoom.</p>';
    document.body.append(box);
    box.querySelector('button').onclick = () => box.close();
    box.onclick = e => { if (e.target === box) box.close(); };
    box.onclose = () => { stop?.(); stop = null; };
  }
  const note = box.querySelector('.view p'), url = b.dataset.stl;
  box.querySelector('b').textContent = b.dataset.name; note.textContent = 'Loading the part';
  box.querySelector('canvas').replaceWith(document.createElement('canvas')); box.showModal(); box.dataset.url = url;
  try {
    const [{ view }, data] = await Promise.all([import('./viewer.js'), get(url)]);
    if (!box.open || box.dataset.url !== url) return;
    stop = view(box.querySelector('canvas'), data.buffer); note.textContent = '';
  } catch { note.textContent = "This part couldn't be shown. You can still download it."; }
});

#!/usr/bin/env python3
"""Builds the Micron mods gallery from the Mods folder. Usage: build.py <Micron repo> <output folder>
Needs: markdown, nh3, numpy, pillow, and gcc. Runs in the Micron "Publish configurator" workflow."""
import html, io, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request
from datetime import date
from pathlib import Path
import markdown, nh3, numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
REPO, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
MODS = REPO / 'Mods'
SLUG = 'PrintersForAnts/Micron'
CONF = json.loads((HERE / 'mods.json').read_text())
IMG = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
CAD = {'.step', '.stp', '.f3d', '.f3z', '.sldasm', '.sldprt', '.dxf'}
esc = lambda s: html.escape(str(s), quote=True)
git = lambda *a: subprocess.run(['git', '-C', str(REPO), '-c', 'core.quotepath=off', *a], capture_output=True, text=True, check=True).stdout
SHA = git('rev-parse', 'HEAD').strip()
RAW = f'https://raw.githubusercontent.com/{SLUG}/{SHA}/'
q = lambda p: urllib.parse.quote(str(p))
Image.MAX_IMAGE_PIXELS = 200_000_000

def slug(s): return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
def tidy(s): return re.sub(r'\s+', ' ', re.sub(r'[_\s]+', ' ', s)).strip()
def size(n): return f'{n/1e6:.1f} MB' if n >= 1e6 else f'{max(1, round(n/1e3))} KB'
def day(s): d = date.fromisoformat(s); return f'{d:%b} {d.day}, {d.year}'

# ---- pictures -------------------------------------------------------------
work = Path(tempfile.mkdtemp())
subprocess.run(['gcc', '-O2', '-o', str(work / 'render'), str(HERE / 'render.c'), '-lm'], check=True)

def load_stl(path):
    b = path.read_bytes()
    if len(b) >= 84:
        n = int.from_bytes(b[80:84], 'little')
        if n and len(b) >= 84 + n * 50:
            r = np.frombuffer(b, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', 9), ('a', '<u2')]), count=n, offset=84)
            return r['v'].copy()
    v = re.findall(rb'vertex\s+(\S+)\s+(\S+)\s+(\S+)', b)
    a = np.array(v, dtype='<f4')
    return a[:len(a) // 3 * 3].reshape(-1, 9)

def render(stl, out, px, color=(0x60, 0xbb, 0x46)):
    try:
        t = load_stl(stl)
        t = t[np.isfinite(t).all(axis=1)]
        r = subprocess.run([str(work / 'render'), str(px), *map(str, color)], input=np.int32(len(t)).tobytes() + t.astype('<f4').tobytes(), capture_output=True, check=True).stdout
        Image.frombytes('RGBA', (px, px), r).save(out, 'WEBP', quality=82)
        return True
    except Exception as e:
        print('  no render for', stl.name, '-', e); return False

def shrink(data, out, px=1400):
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB'); im.thumbnail((px, px))
    im.save(out, 'WEBP', quality=80); return im.size

def fetch(url):
    r = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Micron mods page)'})
    with urllib.request.urlopen(r, timeout=25) as f: return f.read(40_000_000)

# ---- which folders are mods ----------------------------------------------
def listed():
    """Titles and descriptions from the table in Mods/README.md."""
    rows, found = (MODS / 'README.md').read_text(errors='replace').splitlines(), {}
    dirs = {str(p.relative_to(MODS)).lower(): str(p.relative_to(MODS)) for p in MODS.rglob('*') if p.is_dir()}
    for r in rows:
        m = re.match(r'\|[^|]*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|([^|]*)', r)
        if not m: continue
        path = urllib.parse.unquote(m[2]); path = path.split('/Mods/')[-1].removeprefix('./').rstrip('/')
        if path.lower() in dirs: found[dirs[path.lower()]] = (tidy(m[1]), m[3].strip())
    return found

def find_mods():
    for who in sorted(p for p in MODS.iterdir() if p.is_dir()):
        own = [f for f in who.iterdir() if f.is_file() and f.suffix.lower() in CAD | {'.stl', '.zip'}]
        if own: yield who.name, who, sorted(own) + [f for f in who.iterdir() if f.name.lower().startswith('readme')]
        for d in sorted(p for p in who.iterdir() if p.is_dir()):
            for m in (sorted(p for p in d.iterdir() if p.is_dir()) if str(d.relative_to(MODS)) in CONF['split'] else [d]):
                files = sorted(f for f in m.rglob('*') if f.is_file() and not f.name.startswith('.'))
                if files: yield str(m.relative_to(MODS)), m, files

def dates():
    d, now = {}, ''
    for line in git('log', '--no-renames', '--format=@%cs', '--name-only', '--', 'Mods').splitlines():
        if line.startswith('@'): now = line[1:]
        elif line: d.setdefault(line.strip('"'), now)
    return d

GUESS = [('Lighting', 'led|light|neopixel'), ('Probes and endstops', 'klicky|probe|endstop|tap|boop'), ('Fans and filters', 'fan|filter'),
         ('Filament', 'spool|bowden|filament|sfs'), ('Cables and chains', 'chain|umbilical|connector|cable'), ('Toolheads', 'toolhead|carriage|hotend|extruder'),
         ('Panels and skirts', 'skirt|panel|cover|door|display'), ('Electronics', r'wago|din|psu|\bpi\b|pcb|board|mount.*regulator|firmware|config'),
         ('Motion', r'idler|drive|\bz\b|motor|belt|joint'), ('Frame', 'handle|foot|feet|corner|bracket')]
def guess(text):
    return next((c for c, r in GUESS if re.search(r, text, re.I)), 'Extras')

# ---- readmes --------------------------------------------------------------
TAGS = {'a','b','blockquote','br','code','del','em','h2','h3','h4','h5','hr','i','img','li','ol','p','pre','strong','sub','sup','table','tbody','td','th','thead','tr','ul','details','summary'}
def notes(mod, base, files, dest):
    """The readme as safe HTML with local, smaller pictures. Returns html, pictures, first plain sentence."""
    readmes = sorted((f for f in files if re.fullmatch(r'read\.?me(\.(md|txt))?', f.name, re.I)), key=lambda f: len(f.parts))
    pics, used, parts, first = [], set(), [], ''
    many = len([r for r in readmes if r.stat().st_size > 60]) > 1
    for r in readmes:
        text = r.read_text(errors='replace').strip()
        if not text or (r.parent != base and len(text) < 60): continue
        if r.suffix.lower() == '.txt' or r.name.lower() == 'read.me': h = ''.join(f'<p>{esc(p)}</p>' for p in re.split(r'\n\s*\n', text))
        else: h = markdown.markdown(re.sub(r'(?m)^([^\n|>#-][^\n]*)\n(?=[-*] |\d+\. )', r'\1\n\n', text), extensions=['tables', 'fenced_code', 'sane_lists'])
        def img(m):
            tag = m[0]; s = re.search(r'src="([^"]+)"', tag)
            if not s: return ''
            src = html.unescape(s[1]); alt = re.search(r'alt="([^"]*)"', tag); alt = alt[1] if alt else ''
            if alt.lower() in ('image', 'alt text', 'picture') or re.fullmatch(r'[\w-]{20,}|\d{8}_\d+', alt): alt = ''
            try:
                if re.match(r'https?://', src): data = fetch(src)
                else:
                    p = (r.parent / urllib.parse.unquote(src)).resolve()
                    if not p.is_file(): p = next(f for f in files if f.name.lower() == p.name.lower())
                    if REPO not in p.parents: return ''
                    used.add(p); data = p.read_bytes()
                name = f'p{len(pics)+1}.webp'; w, hh = shrink(data, dest / name); pics.append(name)
                return f'<img src="{name}" width="{w}" height="{hh}" loading="lazy" alt="{esc(alt)}">'
            except Exception as e:
                print('  picture not copied:', src, '-', type(e).__name__)
                if not src.startswith('https://'): return ''
                pics.append(src); return f'<img src="{esc(src)}" loading="lazy" alt="{esc(alt)}">'
        def link(m):
            u = html.unescape(m[1])
            if re.match(r'(https?:|mailto:|#)', u): return m[0]
            p = os.path.normpath(os.path.join(r.parent.relative_to(REPO), urllib.parse.unquote(u)))
            return f'href="https://github.com/{SLUG}/tree/main/{q(p)}"'
        h = re.sub(r'<img\b[^>]*>', img, h); h = re.sub(r'href="([^"]+)"', link, h)
        h = re.sub(r'<(/?)h([1-4])\b[^>]*>', lambda m: f'<{m[1]}h{min(5, int(m[2])+1)}>', h)
        h = nh3.clean(h, tags=TAGS, attributes={'a': {'href'}, 'img': {'src', 'alt', 'width', 'height', 'loading'}, 'td': {'align'}, 'th': {'align'}}, url_schemes={'https', 'http', 'mailto'}, link_rel='noopener')
        h = h.replace('<table>', '<div class="scroll"><table>').replace('</table>', '</table></div>')
        plain = re.search(r'<p>((?:(?!</p>).)*[a-z]{3}(?:(?!</p>).)*)</p>', re.sub(r'<img[^>]*>', '', h), re.S)
        if plain and not first: first = tidy(html.unescape(re.sub(r'<[^>]+>', ' ', plain[1])))
        if many and r.parent != base: h = f'<h3>{esc(tidy(str(r.parent.relative_to(base)).replace("/", ", ")))}</h3>' + h
        parts.append(h)
    return '\n'.join(parts), pics, used, first

# ---- pages ----------------------------------------------------------------
TPL = (HERE / 'page.html').read_text()
NAV = re.search(r'<svg.*?</svg>', (HERE.parent / 'configurator-nav.html').read_text(), re.S)[0]
ICON = re.search(r'<link rel="icon"[^>]*>', (HERE.parent / 'configurator-head.html').read_text())[0]
def page(title, desc, path, body, image='https://printersforants.com/img/og.jpg', script=''):
    s = TPL
    for k, v in {'TITLE': esc(title), 'DESC': esc(desc), 'PATH': path, 'IMAGE': esc(image), 'ICON': ICON, 'ANT': NAV, 'SCRIPT': script, 'BODY': body}.items(): s = s.replace('{{' + k + '}}', v)
    f = OUT / path / 'index.html'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(s)

def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for f in ('mods.css', 'mods.js', 'viewer.js'): shutil.copy(HERE / f, OUT)
    table, when, mods = listed(), dates(), []
    for key, base, files in find_mods():
        if key in CONF['hide']: continue
        print(key)
        extra = CONF['mods'].get(key, {}); who = key.split('/')[0]
        t, d = table.get(key, (tidy(base.name), ''))
        path = '/'.join(slug(x) for x in key.split('/')) if '/' in key else f'{slug(key)}/files'
        dest = OUT / path; dest.mkdir(parents=True, exist_ok=True)
        body, pics, used, first = notes(key, base, files, dest)
        title = extra.get('title', t); desc = extra.get('description') or d or (first if len(first) < 180 else first[:170].rsplit(' ', 1)[0] + '…')
        for f in files:
            if f.suffix.lower() in IMG and f.resolve() not in used:
                try: n = f'p{len(pics)+1}.webp'; shrink(f.read_bytes(), dest / n); pics.append(n); used.add(f)
                except Exception as e: print('  unreadable picture', f.name, e)
        rest = [p for p in pics if f'src="{p}"' not in body]
        stl = [f for f in files if f.suffix.lower() == '.stl']
        thumbs = {f: f's{i+1}.webp' for i, f in enumerate(stl)}
        thumbs = {f: n for f, n in thumbs.items() if render(f, dest / n, 200)}
        cover = ''
        if pics:
            cover = pics[0]
            if not cover.startswith('http'):
                im = Image.open(dest / cover).convert('RGBA'); bg = Image.new('RGBA', im.size, '#ffffff'); bg.alpha_composite(im); im = bg.convert('RGB')
                im.thumbnail((900, 900)); im.save(dest / 'cover.webp', 'WEBP', quality=78); cover = 'cover.webp'
        made = max(stl, key=lambda f: (-len(f.parts), f.stat().st_size), default=None)
        drawn = bool(made) and (not cover or cover.startswith('http')) and render(made, dest / 'drawn.webp', 560)
        mods.append(dict(key=key, who=CONF['names'].get(who, who), title=title, desc=desc, cat=extra.get('category') or guess(f'{title} {desc}'),
            path=path, cover=cover, drawn=drawn, date=max((when.get(str(f.relative_to(REPO)), '2021-01-01') for f in files)), files=files, stl=stl))
        m = mods[-1]
        def row(f):
            rel = f.relative_to(REPO); name = f.name; th = thumbs.get(f)
            pic = f'<button class="see" type="button" data-stl="{RAW}{q(rel)}" data-name="{esc(name)}" aria-label="View {esc(name)} in 3D"><img src="{th}" width="200" height="200" loading="lazy" alt=""></button>' if th else ''
            sub = str(f.parent.relative_to(base)); sub = '' if sub == '.' or re.fullmatch(r'(?i)(stls?|cad|step|files)', sub) else sub
            return f'<li>{pic}<span><b>{esc(name)}</b><small>{esc(sub + ", " if sub else "")}{size(f.stat().st_size)}</small></span><a class="get" href="{RAW}{q(rel)}" data-file="{esc(name)}">Download</a></li>'
        def group(head, fs, cls=''): return f'<h2>{head}</h2><ul class="files {cls}">{"".join(map(row, fs))}</ul>' if fs else ''
        other = [f for f in files if f.suffix.lower() not in IMG | {'.stl'} | CAD and not re.fullmatch(r'read\.?me(\.(md|txt))?', f.name, re.I)]
        total = lambda fs: sum(f.stat().st_size for f in fs)
        zipd = lambda fs, label, cls: f'<button class="btn {cls}" type="button" data-zip="{esc(slug(title))}" data-files="{esc(json.dumps([[str(f.relative_to(base)), RAW + q(f.relative_to(REPO))] for f in fs]))}">{label} <small>{size(total(fs))}</small></button>' if fs else ''
        buttons = zipd(stl, 'Download STLs', '') + (zipd(files, 'Download everything', '' if not stl else 'plain') if len(files) != len(stl) else '')
        hero = (f'<img class="hero" src="{esc(cover)}" alt="{esc(title)}"' + (' onerror="this.onerror=null;this.src=\'drawn.webp\';this.classList.add(\'drawn\')"' if drawn else ' onerror="this.remove()"') + '>') if cover else (f'<img class="hero drawn" src="drawn.webp" alt="Drawing of {esc(made.name)}">' if drawn else '')
        gallery = ''.join(f'<img src="{esc(p)}" loading="lazy" alt="">' for p in (rest[1:] if rest and rest[0] == pics[0] else rest))
        page(f'{title} | Micron mods', desc or f'A mod for the Micron by {m["who"]}.', f'{path}/', f'''<div class="wrap mod">
<p class="back"><a href="/Micron/mods/">All mods</a></p>
<div class="top"><div><h1>{esc(title)}</h1><p class="by">by <a href="/Micron/mods/?by={q(m["who"])}">{esc(m["who"])}</a></p><p class="lead">{esc(desc)}</p>
<p class="meta">{esc(m["cat"])}. Updated {day(m["date"])}.</p><div class="go">{buttons}</div><p class="say" role="status"></p>
<p class="meta"><a href="https://github.com/{SLUG}/tree/main/Mods/{q(key)}">See it on GitHub</a></p></div>{hero}</div>
{f'<section class="notes"><h2>Notes from {esc(m["who"])}</h2>{body}</section>' if re.sub(r"<[^>]+>|\s", "", body) or "<img" in body else ''}
{f'<section class="gallery">{gallery}</section>' if gallery else ''}
{group("Printed parts", stl, "pics")}{group("CAD files", [f for f in files if f.suffix.lower() in CAD])}{group("Other files", other)}
</div>''', image=f'https://printersforants.com/Micron/mods/{path}/{cover}' if cover and not cover.startswith('http') else 'https://printersforants.com/img/og.jpg', script='<script type="module" src="/Micron/mods/mods.js"></script>')
    mods.sort(key=lambda m: (m['date'], m['title'].lower()), reverse=True)
    def card(m):
        c = m['cover']; src = c if c.startswith('http') else f'{m["path"]}/{c}' if c else f'{m["path"]}/drawn.webp' if m['drawn'] else ''
        fall = f' onerror="this.onerror=null;this.src=\'{m["path"]}/drawn.webp\';this.classList.add(\'drawn\')"' if c.startswith('http') and m['drawn'] else ' onerror="this.replaceWith(\'No picture yet\')"' if c.startswith('http') else ''
        pic = f'<img src="{esc(src)}"{fall} class="{"" if c else "drawn"}" loading="lazy" alt="">' if src else '<span class="none">No picture yet</span>'
        n = len(m['stl']); count = f'{n} STL{"" if n == 1 else "s"}' if n else f'{len(m["files"])} file{"" if len(m["files"]) == 1 else "s"}'
        find = f'{m["title"]} {m["desc"]} {m["who"]} {m["cat"]} {m["key"]}'.lower()
        return f'<li data-find="{esc(find)}" data-cat="{esc(m["cat"])}" data-by="{esc(m["who"])}" data-date="{m["date"]}" data-title="{esc(m["title"].lower())}"><a href="{m["path"]}/"><div class="pic">{pic}</div><h2>{esc(m["title"])}</h2></a><p>{esc(m["desc"])}</p><p class="meta">{esc(m["who"])}, <time datetime="{m["date"]}">{day(m["date"])}</time>, {count}</p></li>'
    cats = sorted({m['cat'] for m in mods}, key=lambda c: (c == 'Extras', c))
    page('Micron mods | Printers for Ants', 'Community mods for the Micron 3D printer: browse, view the parts in 3D and download them.', '', f'''<div class="band"><div class="wrap"><h1>micron <span>mods</span></h1><p>{len(mods)} mods from the community, free to download and print.</p></div></div>
<div class="wrap"><form class="find" role="search"><label>Search <input id="q" type="search" placeholder="Try klicky, skirt or wago" autocomplete="off"></label><label>Sort by <select id="sort"><option value="new">Newest</option><option value="name">Name</option></select></label></form>
<div class="cats" role="group" aria-label="Type of mod"><button type="button" data-cat="" aria-pressed="true">All</button>{"".join(f'<button type="button" data-cat="{esc(c)}" aria-pressed="false">{esc(c)}</button>' for c in cats)}</div>
<p id="count" role="status">{len(mods)} mods</p>
<ul class="grid">{"".join(map(card, mods))}</ul>
<p id="nothing" hidden>No mods match. <button type="button" class="link" id="clear">Show all mods</button></p>
<section class="foot"><h2>Before you print</h2><p>Mods are made by the community, and some date from before the R1. Check the notes and the date, and ask on <a href="https://discord.gg/VaPfChED23">Discord</a> if you're not sure one fits your printer.</p>
<h2>Share your mod</h2><p>Add a folder to <a href="https://github.com/{SLUG}/tree/main/Mods">Mods on GitHub</a> with your STLs, CAD, pictures and a readme, and open a pull request. It shows up here once it's merged.</p></section></div>''', script='<script type="module" src="/Micron/mods/mods.js"></script>')
    print(len(mods), 'mods')

main()

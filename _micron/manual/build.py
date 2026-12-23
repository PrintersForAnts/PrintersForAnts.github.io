#!/usr/bin/env python3
"""Builds the web version of the Micron manual from the PDF.

    python build.py Micron_R1_Manual_WIP.pdf _site/manual

The words become real text and each diagram becomes a picture, so a new PDF is all it takes to update the site.
Needs pymupdf, pillow and numpy.
"""
import html, itertools, json, re, shutil, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pymupdf
from PIL import Image
from parse import BOX, BULLET, nice, slug, structure

HERE = Path(__file__).parent
ROOT = '/Micron/manual/'
PDF = 'https://github.com/PrintersForAnts/Micron/raw/main/Documentation/Micron_R1_Manual_WIP.pdf'
SPLIT = 25      # chapters with more slides than this get a page for each section
SCALE = 1.3     # pixels for each point of the slide
esc = html.escape

# ---------- text ----------
def rich(line, strip=None):
    out = ''
    for s in line['spans']:
        t = s['text'].replace('\u200b', '').replace('\x0b', ' ')
        if strip: t, strip = re.sub(strip, '', t, count=1), None if re.search(strip, t) else strip
        if not t: continue
        core = esc(t.strip())
        if core and 'Italic' in s['font']: core = f'<i>{core}</i>'
        if core and re.search('Bold', s['font']): core = f'<b>{core}</b>'
        out += (' ' if t[0].isspace() else '') + core + (' ' if t[-1].isspace() and t.strip() else '')
    return out.strip()

def join(parts):
    s = re.sub(r'\s+', ' ', ' '.join(p for p in parts if p))
    s = re.sub(r'</b> <b>|</b><b>', lambda m: ' ' if ' ' in m[0] else '', s)
    s = re.sub(r'</i> <i>', ' ', s)
    s = re.sub(r'(\w+)<b>(?=\w)', r'<b>\1', s)      # bold that starts in the middle of a word
    s = re.sub(r'(https?://[^\s<]+)', r'<a href="\1">\1</a>', s)
    return s

def rows(col):
    """Puts lines in reading order. A bullet or checkbox stored apart from its text, a little higher or lower, is joined to it."""
    out, row = [], []
    for l in sorted(col, key=lambda l: l['y']) + [None]:
        if row and (l is None or l['y'] - row[0]['y'] > 12):
            row.sort(key=lambda l: l['x'])
            if len(row) > 1 and re.fullmatch(rf'[{BULLET}{BOX}]|(\d+|[a-h])\.', row[0]['text']):
                mark, text = row[0], row[1]
                space = dict(mark['spans'][-1], text=' ')
                row[:2] = [dict(text, x=mark['x'], text=mark['text'] + ' ' + text['text'], spans=mark['spans'] + [space] + text['spans'])]
            out += row; row = []
        if l: row.append(l)
    return out

def body(col, key):
    """Turns one column of lines into paragraphs, headings, lists and tables."""
    if not col: return ''
    col = rows(col)
    edge = min(l['x'] for l in col)
    blocks, last = [], None         # block: [kind, [items]]
    i = 0
    while i < len(col):
        l, t = col[i], col[i]['text']
        gap = l['y'] - last['y'] if last else 999
        prev = blocks[-1] if blocks else None
        nxt = col[i + 1] if i + 1 < len(col) else None
        if re.fullmatch(r'\d+', t) and nxt and abs(nxt['y'] - l['y']) < 6 and nxt['x'] - l['x'] < 70:
            if not prev or prev[0] != 'parts': blocks.append(['parts', []]); prev = blocks[-1]
            prev[1].append([t, [rich(nxt)]]); last = nxt; i += 2; continue
        m = re.match(r'(\d+|[a-h])\.\s', t)
        if t[0] == BULLET: kind, strip = 'ul', BULLET + r'\s*'
        elif t[0] in BOX: kind, strip = 'check', BOX + r'\s*'
        elif m: kind, strip = ('ol' if m[1].isdigit() else 'sub'), r'^\s*(\d+|[a-h])\.\s*'
        else: kind = None
        green = l['color'] == 0x60bb46 and 'SemiBold' in l['font']
        if kind == 'sub' and prev and prev[0] == 'ol':
            prev[1][-1].append(['sub', [rich(l, strip)]])
        elif kind:
            if kind == 'sub': kind = 'ol'
            if not prev or prev[0] != kind or (kind == 'ol' and m[1] in '1a'): blocks.append([kind, []]); prev = blocks[-1]
            prev[1].append([rich(l, strip)])
        elif green: blocks.append(['h', [esc(t)]])
        elif prev and prev[0] == 'parts' and gap < 40 and l['x'] - edge > 40: prev[1][-1][1].append(rich(l))
        elif prev and prev[0] in ('ul', 'ol', 'check') and gap < 41 and l['x'] - edge > 20:
            it = prev[1][-1]
            (it[-1][1] if isinstance(it[-1], list) else it).append(rich(l))
        elif prev and prev[0] == 'p' and gap < 41: prev[1].append(rich(l))
        else: blocks.append(['p', [rich(l)]])
        last = l; i += 1
    out, box = '', 0
    for k, items in blocks:
        if k == 'p': out += f'<p>{join(items)}</p>'
        elif k == 'h': out += f'<h3>{esc(nice(html.unescape(items[0])))}</h3>'
        elif k == 'parts': out += '<table class="parts"><tbody>' + ''.join(f'<tr><td>{q}</td><td>{join(n)}</td></tr>' for q, n in items) + '</tbody></table>'
        elif k == 'check':
            out += '<ul class="check">'
            for it in items:
                box += 1; out += f'<li><label><input type="checkbox"><span>{join(it)}</span></label></li>'
            out += '</ul>'
        else:
            out += f'<{k}>'
            for it in items:
                subs = [x for x in it if isinstance(x, list)]
                out += '<li>' + join([x for x in it if not isinstance(x, list)])
                if subs: out += '<ol class="sub">' + ''.join(f'<li>{join(x[1])}</li>' for x in subs) + '</ol>'
                out += '</li>'
            out += f'</{k}>'
    return out

def labels(s):
    """Label text from the diagram, with two-line labels put back together."""
    groups = []
    for l in sorted(s['labels'], key=lambda l: l['y']):
        for g in groups:
            p = g[-1]
            if 0 < l['y'] - p['y'] < 37 and min(l['x1'], p['x1']) - max(l['x'], p['x']) > 0: g.append(l); break
        else: groups.append([l])
    out = []
    for g in groups:
        t = ' '.join(l['text'] for l in g).replace('_ ', '_')
        if t not in out: out.append(t)
    return out

# ---------- pictures ----------
def is_reference(page): return len([i for i in page.get_image_info() if i['bbox'][2] < 1000 and i['width'] > 500 and i['bbox'][2] - i['bbox'][0] < 160]) >= 3

def save(pix, name, out, trim=True):
    im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    if trim:
        a = np.asarray(im).min(axis=2) < 244
        rows, cols = np.where(a.sum(1) > 1)[0], np.where(a.sum(0) > 1)[0]
        if len(rows) < 12 or len(cols) < 12: return None
        p = 14
        im = im.crop((max(0, cols[0] - p), max(0, rows[0] - p), min(im.width, cols[-1] + p), min(im.height, rows[-1] + p)))
    im.save(out / 'img' / name, quality=82, method=4)
    return dict(src=name, w=im.width, h=im.height)

_doc = None
def picture(job):
    global _doc
    pdf, out, n, used, note, concept, ref = job
    if _doc is None: _doc = pymupdf.open(pdf)
    page = _doc[n - 1]; mat = pymupdf.Matrix(SCALE, SCALE)
    if ref:
        found = []
        icons = sorted({tuple(i['bbox']) for i in page.get_image_info() if i['bbox'][2] - i['bbox'][0] < 160})
        for k, b in enumerate(icons):
            r = save(page.get_pixmap(matrix=mat, clip=pymupdf.Rect(b)), f'p{n}-{k + 1}.webp', out)
            if r: found.append(dict(r, box=b))
        return n, found
    clip = pymupdf.Rect(page.rect)
    if concept:             # the dark panel holds the text
        panel = max((d['rect'].x0 for d in page.get_drawings() if d.get('fill') == (1, 1, 1) and d['rect'].height > 1000), default=0)
        clip.x0 = panel + 2
    for x0, y0, x1, y1 in used:
        page.add_redact_annot(pymupdf.Rect(x0 + 1, y0 + 6, x1 - 1, y1 - 6), fill=False)
    page.apply_redactions(images=0, graphics=0)
    if not concept:         # the slash in the chapter heading, and the note box
        for d in page.get_drawings():
            r = d['rect']
            if note and r.x0 < 5 and r.y1 > 700 and d.get('fill') and max(d['fill']) < .4:
                page.add_redact_annot(r + (-2, -2, 2, 2), fill=False)
        page.apply_redactions(images=0, graphics=1, text=1)
        shapes = [d['rect'] for d in page.get_drawings()]
        for x0, y0, x1, y1 in used:         # underlines
            for r in shapes:
                if r.height < 4 and x0 - 4 < r.x0 and r.x1 < x1 + 4 and y0 < r.y0 < y1 + 4: page.add_redact_annot(r + (-1, -1, 1, 1), fill=False)
        page.add_redact_annot(pymupdf.Rect(130, 110, 186, 198), fill=False)
        page.apply_redactions(images=0, graphics=2, text=1)
    return n, save(page.get_pixmap(matrix=mat, clip=clip), f'p{n}.webp', out)

# ---------- pages ----------
def base(t):
    t = re.sub(r'\s*\(\d of \d\)$', '', t)
    return re.split(r'\s+-\s+', t)[0].replace('X-axis', 'X axis')

def sections(ch):
    """Groups a chapter's slides into pages."""
    ss = ch['slides']
    if len(ss) <= SPLIT: return [dict(title=ch['name'], slides=ss, main=True, concept=False)]
    groups = []
    for s in ss:
        t = base(nice(s['title'])) if s['title'] else ''
        if t == 'Builder check' and groups: groups[-1]['slides'].append(s); continue
        g = groups[-1] if groups else None
        if g and g['title'] == t and g['concept'] == s['concept']: g['slides'].append(s)
        elif not groups: groups.append(dict(title=t, slides=[s], concept=False))
        else: groups.append(dict(title=t, slides=[s], concept=s['concept']))
    i = 1
    while i + 1 < len(groups):      # one stray slide in the middle of a section
        a, b, c = groups[i - 1:i + 2]
        if a['title'] == c['title'] and len(b['slides']) == 1 and not b['concept']:
            a['slides'] += b['slides'] + c['slides']; del groups[i:i + 2]
        else: i += 1
    first = groups[0]
    if first['title']: groups.insert(0, dict(title=ch['name'], slides=[], main=True, concept=False))
    else: first.update(title=ch['name'], main=True)
    seen = {}
    for g in groups:
        seen[g['title']] = seen.get(g['title'], 0) + 1
        if seen[g['title']] > 1: g['title'] += ', part %d' % seen[g['title']]
    return groups

def main():
    pdf, out = sys.argv[1], Path(sys.argv[2])
    shutil.rmtree(out, ignore_errors=True); (out / 'img').mkdir(parents=True)
    doc = pymupdf.open(pdf); chapters = structure(doc)
    slides = [s for c in chapters for s in c['slides']]
    if len(chapters) < 5 or len(slides) < 50: sys.exit('This PDF does not look like the manual: its chapter headings were not found.')
    jobs = [(pdf, out, s['n'], [(l['x'], l['y'], l['x1'], l['y1']) for l in s['used']], bool(s['note']), s['concept'], is_reference(doc[s['n'] - 1])) for s in slides]
    with ProcessPoolExecutor() as ex: pics = dict(ex.map(picture, jobs, chunksize=6))

    ant = re.search(r'<svg.*?</svg>', (HERE.parent / 'configurator-nav.html').read_text(), re.S)[0]
    icon = re.search(r'<link rel="icon"[^>]*>', (HERE.parent / 'configurator-head.html').read_text())[0]
    template = (HERE / 'page.html').read_text()
    pages = []
    for c in chapters:
        c['slug'] = slug(c['name']); c['pages'] = sections(c)
        for g in c['pages']:
            g['chapter'] = c
            g['url'] = ROOT + c['slug'] + '/' + ('' if g.get('main') else slug(g['title']) + '/')
            pages.append(g)
    urls = [g['url'] for g in pages]
    assert len(urls) == len(set(urls)), 'two pages share an address'

    index = []
    def step(g, s, heads, prev):
        n, pic, note = s['n'], pics[s['n']], ''
        full = nice(s['title']) if s['title'] else ''
        head = ''
        if full and full != prev and full != g['title']:
            short = full
            if base(full) == g['title'] and ' - ' in full: short = full.split(' - ', 1)[1]; short = short[:1].upper() + short[1:]
            hid = slug(short); k = heads.get(hid, 0); heads[hid] = k + 1
            if k: hid += '-%d' % (k + 1)
            g.setdefault('heads', []).append((hid, short))
            tag = '<span class="tag">Concept</span>' if s['concept'] and not g['concept'] else ''
            head = f'<h2 id="{hid}">{tag}{esc(short)}</h2>'
        if isinstance(pic, list):       # list of common parts: a picture beside each one
            lines = [l for l in s['cols'][0] + sum(s['cols'][1:], []) + s['labels']]
            text = [l for l in s['cols'][0]]; items = ''
            for p in sorted(pic, key=lambda p: (p['box'][0] > 700, p['box'][1])):
                x, y0, y1 = p['box'][2], p['box'][1] - 8, p['box'][3] + 8
                mine = sorted((l for l in lines if 0 < l['x'] - x < 60 and y0 <= l['y'] <= y1), key=lambda l: l['y'])
                name = [l for l in mine if 'SemiBold' in l['font']]; rest = [l for l in mine if l not in name]
                items += f'<li><img src="{ROOT}img/{p["src"]}" width="{p["w"]}" height="{p["h"]}" alt="" loading="lazy"><div><b>{esc(" ".join(l["text"] for l in name))}</b><p>{join([rich(l) for l in rest])}</p></div></li>'
            inner = body(text, f'p{n}') + f'<ul class="ref">{items}</ul>'; fig = ''; labs = []
        else:
            cols = [body(c, f'p{n}' + 'ab'[min(i, 1)]) for i, c in enumerate(s['cols'])]
            cols = [c for c in cols if c]
            labs = labels(s); fig = ''
            wide = not pic and len(cols) > 1
            inner = f'<div class="cols">{"".join(f"<div>{c}</div>" for c in cols)}</div>' if wide else ''.join(cols)
            if pic:
                alt = 'Diagram' + (' labeled ' + '; '.join(labs) if labs else '')
                src = f'{ROOT}img/{pic["src"]}'
                fig = f'<a class="fig" href="{src}" style="--w:{pic["w"]};--h:{pic["h"]}"><img src="{src}" width="{pic["w"]}" height="{pic["h"]}" alt="{esc(alt)}" loading="lazy"></a>'
        if s['note']: note = '<div class="note"><b>Note</b>' + body(s['note'], '') + '</div>'
        plain = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', inner + ' ' + note))).strip()
        index.append([g['url'] + f'#p{n}', full or g['title'], g['chapter']['letter'], g['chapter']['name'], plain, ' '.join(labs)])
        return f'{head}<section class="step{"" if fig else " text"}" id="p{n}"><div class="say">{inner}{note}<a class="num" href="#p{n}" title="Link to this step">Page {n}</a></div>{fig}</section>', full

    for g in pages:
        heads, prev, htmls = {}, '', []
        for s in g['slides']:
            h, prev = step(g, s, heads, prev); htmls.append(h)
        g['html'] = '\n'.join(htmls)

    def toc(cur):
        t = ''
        for c in chapters:
            here = cur and cur['chapter'] is c
            subs = c['pages'][1:]
            if subs: li = ''.join(f'<li><a href="{p["url"]}"{" aria-current=page" if p is cur else ""}>{esc(p["title"])}</a></li>' for p in subs)
            else: li = ''.join(f'<li><a href="{c["pages"][0]["url"]}#{i}">{esc(h)}</a></li>' for i, h in c['pages'][0].get('heads', []))
            on = ' aria-current=page' if c['pages'][0] is cur else ''
            t += f'<li{" class=on" if here else ""}><a class="ch" href="{c["pages"][0]["url"]}"{on}><span>{c["letter"]}</span>{esc(c["name"])}</a>{f"<ul>{li}</ul>" if here and li else ""}</li>'
        return f'<ul class="toc">{t}</ul>'

    def write(url, title, desc, cur, content, cls=''):
        s = template
        for k, v in {'TITLE': esc(title), 'DESC': esc(desc), 'URL': url, 'ICON': icon, 'ANT': ant, 'TOC': toc(cur), 'CLS': cls, 'PDF': PDF, 'BODY': content}.items(): s = s.replace('{{' + k + '}}', v)
        d = out / url[len(ROOT):]; d.mkdir(parents=True, exist_ok=True); (d / 'index.html').write_text(s)

    empty = [n for g in pages for n in re.findall(r'id="p(\d+)"(?:(?!</section>).)*?(?:<li></li>|<span></span></label>)', g['html'], re.S)]
    if empty: print('::warning::Empty list items on page', ', '.join(empty))
    for i, g in enumerate(pages):
        c = g['chapter']; more = ''
        if g.get('main'):
            top = f'<h1 class="chap"><span>{c["letter"]}</span>{esc(c["name"])}</h1>'
            if len(c['pages']) > 1:
                more = '<h2>In this chapter</h2><ol class="inside">' + ''.join(f'<li><a href="{p["url"]}">{esc(p["title"])}</a></li>' for p in c['pages'][1:]) + '</ol>'
        else:
            top = f'<p class="crumb"><a href="{c["pages"][0]["url"]}"><span>{c["letter"]}</span> {esc(c["name"])}</a></p><h1>{esc(g["title"])}</h1>' + ('<p class="tag">Concept</p>' if g['concept'] else '')
        nav = ''
        for word, j in (('Previous', i - 1), ('Next', i + 1)):
            if 0 <= j < len(pages): nav += f'<a rel="{word[:4].lower()}" class="{word[:4].lower()}" href="{pages[j]["url"]}"><small>{word}</small>{esc(pages[j]["title"])}</a>'
        title = g['title'] if g.get('main') else f'{g["title"]} | {c["name"]}'
        write(g['url'], title + ' | Micron R1 manual', f'{g["title"]}: step-by-step instructions from the Micron R1 assembly manual.', g, top + g['html'] + more + f'<nav class="turn" aria-label="Pages">{nav}</nav>')
    rows = ''
    for c in chapters:
        subs = [(p['url'], p['title']) for p in c['pages'][1:]] or [(c['pages'][0]['url'] + '#' + i, h) for i, h in c['pages'][0].get('heads', [])]
        rows += f'<li><h2><a href="{c["pages"][0]["url"]}"><span>{c["letter"]}</span>{esc(c["name"])}</a></h2><p>{"".join(f"<a href={chr(34)}{u}{chr(34)}>{esc(t)}</a> " for u, t in subs)}</p></li>'
    ver = re.search(r'V(\d{6})', doc[0].get_text()); when = ''
    if ver:
        import datetime
        d = datetime.datetime.strptime(ver[1], '%m%d%y'); when = f' This is the {d:%B} {d.day}, {d.year} version.'
    intro = f'<h1>Micron R1 assembly manual</h1><p class="lead">Written for the LDO Micron+ 180 kit, so other kits may differ in places.{when}</p><p>Page numbers match the <a href="{PDF}">PDF</a>. Tick off the builder checks as you go. Your progress is saved on this device.</p>'
    write(ROOT, 'Micron R1 assembly manual | Printers for Ants', 'The Micron R1 build manual as a searchable website, from frame to wiring.', None, intro + f'<ol class="all">{rows}</ol>', 'front')
    (out / 'search.json').write_text(json.dumps(index, ensure_ascii=False, separators=(',', ':')))
    for f in ('manual.css', 'manual.js'): shutil.copy(HERE / f, out / f)
    print(f'{len(slides)} slides, {len(pages)} pages, {sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6:.1f} MB')

if __name__ == '__main__': main()

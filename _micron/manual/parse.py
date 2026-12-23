"""Reads the text of the Micron manual (a PDF exported from Google Slides) into chapters, pages and steps."""
import re

KEEP = {'2GT','16T','64T','DIN','SSR','WAGO','LDO','PCB','MIC6','XY','A/B','PSU','LED','CAN','AC','DC','PE','PTFE','STL','BHCS','SHCS','KGLM','MGN7H','MGN9H'}
NAMES = {'raspberry pi':'Raspberry Pi','corexy':'CoreXY','din':'DIN'}
BODY = ('Figtree-Regular','Figtree-SemiBold','Figtree-SemiBoldItalic','Figtree-Italic','ArialMT','Arial-ItalicMT','MS-PGothic')
BULLET, BOX = '●', '▢'

def nice(t):
    """PREPPING A EXTRUSIONS -> Prepping A extrusions"""
    out = []
    for w in t.split():
        core = w.strip('(),')
        out.append(w if core in KEEP or len(core) == 1 or re.search(r'\d', core) and not core.isdigit() else w.lower())
    s = ' '.join(out)
    for a, b in NAMES.items():
        s = re.sub(r'\b%s\b' % a, b, s)
    return s[:1].upper() + s[1:]

def slug(t):
    return re.sub(r'[^a-z0-9]+', '-', t.lower().replace('a/b', 'ab')).strip('-')

def lines(page):
    out = []
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            sp = [s for s in l['spans'] if s['text']]
            if not ''.join(s['text'] for s in sp).strip():
                continue
            big = max(sp, key=lambda s: len(s['text'].strip()))
            out.append(dict(x=l['bbox'][0], y=l['bbox'][1], x1=l['bbox'][2], y1=l['bbox'][3], spans=sp,
                            text=''.join(s['text'] for s in sp).strip(), font=big['font'], size=big['size'],
                            color=big['color'], first=next(s['font'] for s in sp if s['text'].strip())))
    return sorted(out, key=lambda l: (round(l['y']), l['x']))

def split(page):
    """Sorts a slide's lines into chapter heading, title, columns of body text, note and diagram labels."""
    r = dict(chapter=None, letter=None, title='', cols=[], note=[], labels=[], used=[])
    rest = []
    for l in lines(page):
        if l['size'] > 60 and 'Figtree' in l['font']:
            if len(l['text']) == 1 and l['x'] < 150: r['letter'] = l['text']
            else: r['chapter'] = l['text']
            r['used'].append(l)
        elif l['y'] > 1015 and l['x'] < 60: r['used'].append(l)
        elif l['size'] > 36 and l['x'] < 230 and 'Bold' not in l['font'][:12]:
            r['title'] = (r['title'] + ' ' + l['text']).strip(); r['used'].append(l)
        else: rest.append(l)
    # the dark note box in the bottom left corner
    head = [l for l in rest if l['text'] == 'NOTE' and l['x'] < 120]
    if head:
        y = head[0]['y']
        r['note'] = [l for l in rest if l['x'] < 170 and l['y'] > y and l['color'] == 0xffffff]
        r['used'] += r['note'] + head
        rest = [l for l in rest if l not in r['note'] and l not in head]
    body = [l for l in rest if l['font'] in BODY or l['first'] in ('ArialMT', 'MS-PGothic')]
    # a column is a left edge that several lines share
    edges = []
    for e in sorted({round(l['x']) for l in body if l['x'] > 600}):
        near = [l for l in body if -1 <= l['x'] - e <= 38]
        semi = [l for l in near if 'SemiBold' in l['font']]
        if len(near) >= 3 and semi and semi[0]['x'] - e < 6 and not (edges and e - edges[-1] < 60):
            edges.append(e)
    left = [l for l in body if 185 <= l['x'] < 262]
    r['cols'].append(left)
    for e in edges:
        r['cols'].append([l for l in body if -6 <= l['x'] - e <= 45])
    got = [l for c in r['cols'] for l in c]
    r['used'] += got
    r['labels'] = [l for l in rest if l not in got]
    return r

def structure(doc):
    chapters, cur = [], None
    for page in doc:
        s = split(page); s['n'] = page.number + 1
        if s['chapter'] is None: continue
        if s['letter']:
            if not cur or cur['letter'] != s['letter']:
                cur = dict(letter=s['letter'], name=nice(s['chapter']), slides=[]); chapters.append(cur)
        if cur is None: continue
        s['concept'] = s['chapter'].strip() == 'CONCEPT'
        cur['slides'].append(s)
    return chapters

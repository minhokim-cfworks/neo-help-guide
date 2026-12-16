# One-off importer for a Freshdesk Solutions JSON export.
# Usage: pip install markdownify beautifulsoup4 && python scripts/import_freshdesk.py Solutions.json .
# Writes pages under docs/, downloads images to docs/assets/images/, and prints the nav to paste into mkdocs.yml (in import-report.json).
import json, re, sys, os, html, hashlib, urllib.request, concurrent.futures as cf
from bs4 import BeautifulSoup, NavigableString
from markdownify import MarkdownConverter

SRC, OUT = sys.argv[1], sys.argv[2]   # export json, repo root
DOCS = os.path.join(OUT, 'docs')
IMG_DIR = os.path.join(DOCS, 'assets', 'images')
os.makedirs(IMG_DIR, exist_ok=True)
data = json.load(open(SRC))

def slug(s):
    s = html.unescape(s).lower().replace('&', ' and ')
    s = re.sub(r"[’'()*]", '', s)
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:70].strip('-')

# ---- plan pages ----
cats = []  # (cat, [(folder, [articles])])
for c in data:
    c = c['category']
    c['name'] = re.sub(r'\bNeo\b', 'NEO', c['name'])
    folders = []
    for f in sorted(c['all_folders'], key=lambda f: f['position'] or 0):
        if f['visibility'] != 1: continue
        f['name'] = re.sub(r'\bNeo\b', 'NEO', f['name'])          # agents-only / restricted
        arts = [a for a in sorted(f['articles'], key=lambda a: a['position'] or 0) if a['status'] == 2]
        if arts: folders.append((f, arts))
    if c['name'] == 'Support': continue            # just the support email; lives on Contact page
    if folders: cats.append((c, folders))

art_path, folder_path, cat_path = {}, {}, {}
for c, folders in cats:
    cs = slug(c['name']); cat_path[c['id']] = f'{cs}/index.md'
    flat = len(folders) == 1
    for f, arts in folders:
        fs = cs if flat else f'{cs}/{slug(f["name"])}'
        folder_path[f['id']] = f'{fs}/index.md' if not flat else f'{cs}/index.md'
        used = set()
        for a in arts:
            s = slug(a['title']) or str(a['id'])
            while s in used: s += '-2'
            used.add(s); art_path[a['id']] = f'{fs}/{s}.md'

def rel(frm, to):
    return os.path.relpath(to, os.path.dirname(frm)).replace(os.sep, '/')

# ---- images ----
img_jobs = {}
def img_local(url):
    m = re.search(r'/attachments/production/(\d+)/original/[^?]*?(\.\w+)(\?|$)', url)
    name = f'{m.group(1)}{m.group(2).lower()}' if m else hashlib.sha1(url.encode()).hexdigest()[:16] + '.png'
    img_jobs[name] = html.unescape(url)
    return f'assets/images/{name}'

def fetch(item):
    name, url = item
    p = os.path.join(IMG_DIR, name)
    if os.path.exists(p): return None
    try:
        with urllib.request.urlopen(url, timeout=60) as r: open(p, 'wb').write(r.read())
    except Exception as e: return f'{name}: {e}'

# ---- html -> md ----
class Conv(MarkdownConverter):
    def convert_img(self, el, text, parent_tags=None, **kw):
        src = el.get('src', '')
        if not src: return ''
        w = el.get('width')
        attrs = (f'width="{w}" ' if w else '') + 'loading=lazy'
        return f'\n\n![]({src}){{ {attrs} }}\n\n'

STEP = re.compile(r'^(\d+)\\\.\s+(.*)$')

def structure(md, title):
    """Tidy the imported article: real headings, styled steps, and a table of contents."""
    blocks = md.split('\n\n')
    out = []
    for b in blocks:
        b = b.strip()
        if not b: continue
        # A bold-only short line used as a heading in Freshdesk -> real heading
        m = re.fullmatch(r'\*\*([^*!\n]{3,70}?)\*\*', b)
        if m and not re.match(r'(?i)(note|tip|important)\b', m.group(1).strip()):
            b = '## ' + m.group(1).strip()
        if b.startswith('## '):
            h = b[3:].strip().strip('*').strip()
            sm = re.match(r'^(\d+)\\?\.\s+(.*)$', h)
            if sm:                                   # a step written as a heading
                b = f'{sm.group(1)}\\. {sm.group(2)}'
            elif len(h) > 70 or re.match(r'(?i)^(note|\\?\*)', h) or h.endswith(':') and len(h) < 12:
                b = f'**{h}**'                     # a sentence or label, not a heading
            else:
                h = h.rstrip('.: ').strip()
                b = '## ' + h if h else ''
        sm = STEP.match(b)
        if sm and '\n' not in b:
            b = f'<span class="neo-step__num">{sm.group(1)}</span> {sm.group(2)}\n{{: .neo-step }}'
        if b: out.append(b)
    # Pages without any heading still get a table of contents
    if not any(x.startswith('## ') for x in out):
        if title[:4].strip().isdigit() and 'error code' in title.lower():
            text = ' '.join(x for x in out)
            parts = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text, maxsplit=1)
            out = ['## What this error means', parts[0]]
            if len(parts) > 1: out += ['## How to fix it', parts[1]]
        else:
            first_step = next((i for i, x in enumerate(out) if 'neo-step__num' in x), None)
            first_table = next((i for i, x in enumerate(out) if x.startswith('|')), None)
            if first_step is not None:
                out.insert(first_step, '## Steps')
            elif first_table is not None:
                out.insert(first_table, '## Codes')
            if first_step not in (None, 0) or first_table not in (None, 0):
                out.insert(0, '## Overview')
    return '\n\n'.join(out)

def clean(desc, page):
    soup = BeautifulSoup(desc, 'html.parser')
    for t in soup.find_all('img'):
        w = re.search(r'(?<![-\w])width:\s*(\d+)px', t.get('style', ''))
        if w: t['width'] = w.group(1)
    for t in soup.find_all(True):
        for att in list(t.attrs):
            if att not in ('href', 'src', 'colspan', 'rowspan', 'width'): del t[att]
    for t in soup.find_all(['h1', 'h2']):
        if not t.get_text(strip=True) and not t.find('img'): t.decompose(); continue
        if t.find('img'):
            t.name = 'p'; continue
        t.name = 'h2'
    for t in soup.find_all(['h3', 'h4', 'h5', 'h6', 'blockquote']):
        t.name = 'p'
    for t in soup.find_all('span'): t.unwrap()
    for t in soup.find_all('img'):
        t['src'] = rel(page, img_local(t['src']))
    for t in soup.find_all('a'):
        h = html.unescape(t.get('href', ''))
        m = re.search(r'freshdesk\.com/.*solutions/articles/(\d+)', h)
        f = re.search(r'freshdesk\.com/.*solutions/folders/(\d+)', h)
        if m and int(m.group(1)) in art_path: t['href'] = rel(page, art_path[int(m.group(1))])
        elif f and int(f.group(1)) in folder_path: t['href'] = rel(page, folder_path[int(f.group(1))])
        elif 'amazonaws.com' in h:
            t['href'] = rel(page, img_local(h))
        elif 'freshdesk.com' in h: broken.append((page, h)); t.unwrap()
    md = Conv(heading_style='ATX', bullets='-', escape_misc=False, escape_underscores=False).convert(str(soup))
    md = md.replace('\xa0', ' ')
    # a step like "4. Click..." on its own would become a list starting at 1: escape it
    md = re.sub(r'(?m)^(\s*)(\d+)\. ', r'\1\2\\. ', md)
    md = re.sub(r'(?m)[ \t]+$', '', md)
    md = re.sub(r'(?m)^[ \t]+(?!([-*+]|\d+\.) )', '', md)
    md = re.sub(r'(?m)^(#+ )\*\*(.*?)\*\*$', r'\1\2', md)
    md = re.sub(r'(?m)^(#+ .*?) {2,}', r'\1 ', md)
    md = re.sub(r'(?m)^\*\*\s*\*\*$', '', md)
    md = re.sub(r'\bNeo\b', 'NEO', md)  # brand name is always written in capitals
    md = re.sub(r'\n{3,}', '\n\n', md).strip()
    return md

broken = []
def write(path, text):
    p = os.path.join(DOCS, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write(text.rstrip() + '\n')

def desc_of(c):
    d = (c.get('description') or '').strip()
    d = re.sub(r'\s*Please contact us at \S+ if these articles have not answered your queries\.?', '', d).strip()
    return d

nav = []
report = []
for c, folders in cats:
    flat = len(folders) == 1
    cnav = [cat_path[c['id']]]
    lines = [f'# {c["name"]}', '']
    if desc_of(c): lines += [desc_of(c), '']
    for f, arts in folders:
        fnav = []
        if not flat:
            write(folder_path[f['id']], f'# {f["name"]}\n\n' + '\n'.join(f'- [{re.sub(chr(92)+"s+", " ", html.unescape(a["title"])).strip()}]({rel(folder_path[f["id"]], art_path[a["id"]])})' for a in arts))
            lines += [f'## {f["name"]}', '']
            fnav.append(folder_path[f['id']])
        for a in arts:
            p = art_path[a['id']]; t = re.sub(r'\bNeo\b', 'NEO', re.sub(r'\s+', ' ', html.unescape(a['title'])).strip())
            body = structure(clean(a['description'], p), t)
            write(p, f'# {t}\n\n{body}\n')
            lines.append(f'- [{t}]({rel(cat_path[c["id"]], p)})')
            fnav.append({t: p})
            report.append((c['name'], f['name'], t, a['updated_at'][:10], a['hits'], p))
        lines.append('')
        if flat: cnav += fnav
        else: cnav.append({f['name']: fnav})
    write(cat_path[c['id']], '\n'.join(lines))
    nav.append({c['name']: cnav})

with cf.ThreadPoolExecutor(16) as ex:
    errs = [e for e in ex.map(fetch, img_jobs.items()) if e]
json.dump({'nav': nav, 'report': report, 'broken': broken, 'img_errors': errs, 'images': len(img_jobs)}, open('import-report.json', 'w'), indent=1)
print(len(report), 'articles', len(img_jobs), 'images', len(errs), 'img errors', len(broken), 'broken links')

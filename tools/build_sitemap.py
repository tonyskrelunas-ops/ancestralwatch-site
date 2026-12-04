#!/usr/bin/env python3
"""Build sitemap.xml from the pages in this repository (Ancestral Peaks and Ancestral Watch use the same script).

    python3 tools/build_sitemap.py           writes sitemap.xml at the site root
    python3 tools/build_sitemap.py --check   only says whether sitemap.xml is up to date (exit 1 if not)

Which pages go in: every .html page in the repository (committed, or new and not yet committed) that
  - is not in one of the private or kept-out folders below (the same folders robots.txt names, and more),
  - carries no <meta name="robots" content="noindex">,
  - and whose canonical, if it has one, is its own address.
lastmod: the date of the last commit that touched the page. Commits whose message contains [head-only] are skipped,
so a change to head tags alone does not make every page look new. A page not committed yet gets today's date.
Language twins: the pages' own hreflang links, joined into groups, so every twin lists all of its twins and itself,
plus x-default (the English one). Ancestral Watch's translation routine adds its own pages to sitemap.xml; running
this script afterwards rewrites the file whole with dates and twins.
Made 12/4/2026 so Ancestral Peaks and Ancestral Watch can be found by their names.
"""
import os, re, sys, html, subprocess, datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DOMAIN = open(os.path.join(ROOT, 'CNAME')).read().strip()
BASE = 'https://' + DOMAIN
KEEP_OUT = {
    # private folders (also named in robots.txt). Pages kept out with a robots noindex alone (the ad pages under share/,
    # begin/, the edition days, forwarding pages, 404) need no entry here: the noindex keeps them out.
    'ancestralpeaks.com': ['_review/', 'versions/', 'next/', 'home-next/', 'films/new/', 'family/', 'friends/', 'member/',
                           'reader/', 'stone-breath/listen/', 'stone-breath/open/', 'far-messengers/open/',
                           'far-messengers/read.html', 'council-fire/open/', 'play/next/', 'play/versions/', 'work/assets/'],
    'ancestralwatch.com': ['_review/', 'versions/', 'next/', 'series/stone-breath/compare/',
                           'series/stone-breath/edition-preview/', 'thanks/', 'google'],
}[DOMAIN]
LANG_ORDER = {'en': 0, 'ja': 1, 'lt': 2}

def git(*a):
    return subprocess.run(['git', '-C', ROOT] + list(a), capture_output=True, text=True).stdout

def read(f):
    p = os.path.join(ROOT, f)
    if os.path.isfile(p): return open(p, encoding='utf-8', errors='replace').read()
    return git('show', 'HEAD:' + f)          # a sparse copy: the committed page

def attr(tag, name):
    m = re.search(r'\s' + name + r'\s*=\s*("([^"]*)"|\'([^\']*)\')', tag, re.I)
    return html.unescape(m.group(2) if m.group(2) is not None else m.group(3)) if m else None

def head(s):
    i = s.lower().find('</head>')
    h = s[:i] if i >= 0 else ''
    return re.sub(r'<!--.*?-->', '', h, flags=re.S)

def url_of(f):
    if f == 'index.html': return BASE + '/'
    if f.endswith('/index.html'): return BASE + '/' + f[:-len('index.html')]
    return BASE + '/' + f

tracked = git('ls-files', '*.html').split('\n')
untracked = git('ls-files', '--others', '--exclude-standard', '*.html').split('\n')
today = datetime.date.today().isoformat()
pages = {}
for f in sorted(set(x for x in tracked + untracked if x)):
    if any(f.startswith(k) for k in KEEP_OUT): continue
    s = read(f); h = head(s)
    if not h or not re.search(r'<title', h, re.I): continue
    metas = re.findall(r'<meta\b[^>]*>', h, re.I); links = re.findall(r'<link\b[^>]*>', h, re.I)
    if any((attr(m, 'name') or '').lower() == 'robots' and 'noindex' in (attr(m, 'content') or '').lower() for m in metas): continue
    url = url_of(f)
    canon = [attr(l, 'href') for l in links if (attr(l, 'rel') or '').lower() == 'canonical']
    if canon and canon[0] != url: continue
    lm = re.search(r'<html\b[^>]*\blang\s*=\s*"([^"]*)"', s, re.I)
    alts = [(attr(l, 'hreflang'), attr(l, 'href')) for l in links if (attr(l, 'rel') or '').lower() == 'alternate' and attr(l, 'hreflang')]
    if f in untracked: date = today
    else: date = git('log', '-1', '--format=%cs', '--invert-grep', '-F', '--grep=[head-only]', '--', f).strip() or today
    pages[url] = {'lang': (lm.group(1) if lm else 'en').split('-')[0], 'alts': alts, 'lastmod': date}

# language twins: join every page to the pages its hreflang links name (both ways), then check each group
adj = {u: set() for u in pages}
for u, p in pages.items():
    for lg, href in p['alts']:
        if href in pages and href != u and lg != 'x-default':
            adj[u].add(href); adj[href].add(u)
groups, seen = {}, set()
for u in pages:
    if u in seen or not adj[u]: continue
    comp, st = [], [u]
    while st:
        x = st.pop()
        if x in seen: continue
        seen.add(x); comp.append(x); st += adj[x]
    langs = [pages[c]['lang'] for c in comp]
    if len(set(langs)) != len(langs):
        print('twins with a repeated language, each keeps only its own links:', sorted(comp), file=sys.stderr)
        for c in comp:
            own = [(lg, h) for lg, h in pages[c]['alts'] if h in pages]
            groups[c] = own
        continue
    members = sorted(((pages[c]['lang'], c) for c in comp), key=lambda x: LANG_ORDER.get(x[0], 9))
    en = [c for lg, c in members if lg == 'en']
    links = members + ([('x-default', en[0])] if en else [])
    for c in comp: groups[c] = links

def key(u):
    return (0 if u == BASE + '/' else 1, u)
out = ['<?xml version="1.0" encoding="UTF-8"?>',
       '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
for u in sorted(pages, key=key):
    out.append(f'  <url>\n    <loc>{html.escape(u)}</loc>\n    <lastmod>{pages[u]["lastmod"]}</lastmod>')
    for lg, h in groups.get(u, []):
        out.append(f'    <xhtml:link rel="alternate" hreflang="{lg}" href="{html.escape(h)}"/>')
    out.append('  </url>')
out.append('</urlset>')
xml = '\n'.join(out) + '\n'

target = os.path.join(ROOT, 'sitemap.xml')
old = open(target, encoding='utf-8').read() if os.path.exists(target) else ''
if '--check' in sys.argv:
    print('sitemap.xml is up to date' if old == xml else 'sitemap.xml is out of date: run python3 tools/build_sitemap.py')
    sys.exit(0 if old == xml else 1)
open(target, 'w', encoding='utf-8').write(xml)
print(f'sitemap.xml: {len(pages)} pages, {sum(1 for u in pages if u in groups)} with language twins')

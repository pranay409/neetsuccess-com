"""Build 404.html: a friendly 'page not found' page with links to the site's best guides.
Run from the repo root: python3 scripts/page404.py"""
import html, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import tracker, cta

def _title(path):
    try:
        t = re.search(r'<title>(.*?)</title>', open(path, encoding='utf-8').read(), re.S).group(1)
        return html.unescape(re.split(r'\s[|\-–—]\s', t.strip())[0]).strip()
    except Exception:
        return None

def build(root='.'):
    domain = open(os.path.join(root, 'CNAME')).read().strip().replace('www.', '')
    arts = json.load(open(os.path.join(root, 'articles.json')))
    arts = sorted(arts, key=lambda a: a.get('date', ''), reverse=True)
    recent = {a['url'].split(domain)[-1] for a in arts[:5]}
    home = open(os.path.join(root, 'index.html'), encoding='utf-8').read()
    m = re.search(r'padhle-start-here.*?</section>', home, re.S)
    src = m.group(0) if m else home
    guides, seen = [], set()
    for href in re.findall(r'href="([^"#?]+\.html)"', src):
        p = href.split(domain)[-1]
        if not p.startswith('/'): p = '/' + p
        if p in seen or p in recent or p in ('/index.html', '/articles.html', '/404.html'): continue
        f = os.path.join(root, p.lstrip('/'))
        if not os.path.exists(f): continue
        t = _title(f)
        if t: guides.append((p, t)); seen.add(p)
        if len(guides) == 5: break
    latest = [(a['url'].split(domain)[-1], a['title']) for a in arts[:5]]
    li = lambda items: ''.join(f'<li><a href="{html.escape(p)}">{html.escape(t)}</a></li>' for p, t in items)
    page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Page not found | {domain}</title>
<meta name="robots" content="noindex">
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1f2937;background:#fff;margin:0;line-height:1.6}}
main{{max-width:760px;margin:0 auto;padding:40px 20px}}
h1{{font-size:1.8rem;margin:0 0 8px}} h2{{font-size:1.2rem;margin:28px 0 8px}}
a{{color:#c2410c;font-weight:600;text-decoration:none}} a:hover{{text-decoration:underline}}
li{{margin:6px 0}} .home{{display:inline-block;margin-top:12px;padding:10px 18px;border-radius:8px;background:#f97316;color:#fff}}
</style>
</head>
<body>
<main>
<h1>Sorry, this page is not here</h1>
<p>The link may be old or typed wrong. These guides on {domain} are a good place to continue.</p>
<a class="home" href="/">Go to the {domain} homepage</a>
{f'<h2>Most useful guides</h2><ol>{li(guides)}</ol>' if guides else ''}
<h2>Latest articles</h2><ul>{li(latest)}</ul>
<p><a href="/articles.html">See all articles</a></p>
</main>
</body>
</html>
'''
    page = cta.add_cta(page, domain)
    page = tracker.add_tracker(page)
    open(os.path.join(root, '404.html'), 'w', encoding='utf-8').write(page)
    return guides, latest

if __name__ == '__main__':
    g, l = build('.')
    print(f'404.html built: {len(g)} guides, {len(l)} latest')

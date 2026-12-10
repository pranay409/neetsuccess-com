"""Light topic links between the sister blog sites.

One sentence, at most, per article, pointing to a post on ANOTHER of our sites that
covers the same chapter from a different angle. Rules (keep it light, never a network
footprint):
  - only same audience (NEET sites with NEET sites, CBSE 9 with CBSE 10)
  - only when the chapter clearly matches
  - never to a post with the same title (63 titles are reused across neet2027/2028,
    neetaspirant, neetsuccess)
  - never to a noindex (corrected) page
  - backfill: each page gets at most 2 such links coming in, and never A->B plus B->A
  - no sitewide footers, blogrolls or "our other sites" boxes

Used two ways:
  python scripts/sister_links.py backfill <folder with all 9 repos>   (run once, locally)
  seo_boost.refresh_after_publish -> add_for_new(html, url)           (every new post)
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

MARKER = "<!-- sister-link -->"
RELATED_MARKER = "<!-- padhle-related -->"
SITES = ["neetaspirant.com", "neetdropper.com", "neet2027.org", "neet2028.org", "neetsuccess.com",
         "neetexam.org", "neetgov.com", "cbseclass9.com", "cbseclass10.com"]

STOP = set(("a an and the of for in to on with vs neet droppers dropper cbse class 9 10 ix x complete "
            "chapter guide notes explained high yield topics physics chemistry biology botany zoology "
            "2026 2027 2028 ug your you how what why is are").split())
GENERIC = set("strategy tip tips mistake mistakes revision preparation plan study important question questions".split())


def group(site):
    return "cbse" if site.startswith("cbse") else "neet"


def topic(title):
    s = re.split(r"\s+for\s+(?:neet|cbse)|:|\?|\s[—–-]\s|\(", title, flags=re.I)[0]
    s = re.sub(r"^neet\s+(physics|chemistry|biology|botany|zoology)?\s*:?", "", s.strip(), flags=re.I)
    return s.strip()


def toks(s):
    w = re.findall(r"[a-z]+", s.lower().replace("'s", ""))
    return frozenset(x.rstrip("s") if len(x) > 4 else x for x in w if x not in STOP)


def same_title(a, b):
    ta, tb = toks(a), toks(b)
    return bool(ta) and len(ta & tb) / len(ta | tb) >= 0.6


def score(src_title, dst_title):
    a, b = toks(topic(src_title)), toks(topic(dst_title))
    if not a or not b or not (a - GENERIC) or not (b - GENERIC):
        return 0.0
    shared = a & b
    if not (shared - GENERIC):
        return 0.0
    j = len(shared) / len(a | b)
    if a == b or (j >= 0.67 and len(shared) >= 2):
        return j
    return 0.0


def _h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16)


def sentence(src_url, dst):
    t = topic(dst["title"])
    link = f'<a href="{dst["url"]}">{dst["title"]}</a>'
    site = dst["site"]
    variants = [
        f"Studying {t} from another angle? {site} has a separate guide: {link}.",
        f"For more practice on {t}, read {link} on {site}.",
        f"Another take on this chapter: {link} ({site}).",
        f"If you want {t} explained differently, see {link} on {site}.",
    ]
    text = variants[_h(src_url) % len(variants)]
    return (MARKER + '<p style="max-width:760px;margin:24px auto 0;padding:0 20px;font-size:16px;line-height:1.6;'
            'font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif">' + text + "</p>\n")


def insert(html, block):
    if MARKER in html:
        return html
    i = html.find(RELATED_MARKER)
    if i == -1:
        low = html.lower()
        for anchor in ("<!-- padhle-cta -->", "<footer", "</body>"):
            i = low.find(anchor) if anchor != "</body>" else low.rfind(anchor)
            if i != -1:
                break
    if i == -1:
        return html
    return html[:i] + block + html[i:]


def candidates(src_site, src_url, src_title, items):
    out = []
    for d in items:
        if d["site"] == src_site or group(d["site"]) != group(src_site) or d["url"] == src_url:
            continue
        if same_title(src_title, d["title"]):
            continue
        s = score(src_title, d["title"])
        if s:
            out.append((s, d))
    return out


# ---------------------------------------------------------------- new posts (runs in GitHub Actions)
def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (sister-links)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def add_for_new(html, url):
    """Add one sister link to a freshly generated article. Never raises."""
    try:
        if MARKER in html:
            return html
        own = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I) or re.search(r"<title>(.*?)</title>", html, re.S | re.I)
        if not m:
            return html
        title = re.sub(r"<[^>]+>|\s+\|.*$", "", m.group(1)).strip()
        items = []
        for site in SITES:
            if site == own or group(site) != group(own):
                continue
            try:
                for a in json.loads(_get(f"https://{site}/articles.json")):
                    items.append(dict(site=site, url=a["url"], title=a["title"]))
            except Exception:
                continue
        cands = candidates(own, url, title, items)
        cands.sort(key=lambda x: (-x[0], _h(url + x[1]["url"])))
        for _, d in cands[:4]:
            try:
                page = _get(d["url"])
            except Exception:
                continue
            if re.search(r"<meta[^>]+noindex", page, re.I):
                continue
            return insert(html, sentence(url, d))
        return html
    except Exception as e:  # never block publishing
        print(f"sister_links: skipped ({e})")
        return html


# ---------------------------------------------------------------- one-time backfill (local)
def load(base):
    idx = []
    for r in sorted(os.listdir(base)):
        cname = os.path.join(base, r, "CNAME")
        if not os.path.isfile(cname):
            continue
        site = open(cname).read().strip().replace("www.", "")
        for a in json.load(open(os.path.join(base, r, "articles.json"))):
            p = a["url"].split(site, 1)[-1].lstrip("/")
            f = os.path.join(base, r, p)
            if not os.path.exists(f):
                continue
            h = open(f, encoding="utf-8", errors="ignore").read()
            if re.search(r"<meta[^>]+noindex", h, re.I):
                continue
            idx.append(dict(site=site, file=f, url=a["url"], title=a["title"], has=MARKER in h))
    return idx


def plan(idx, max_in=2):
    inbound, links = {}, {}
    for s in idx:
        if s["has"]:
            continue
        cands = candidates(s["site"], s["url"], s["title"], idx)
        cands = [c for c in cands if inbound.get(c[1]["url"], 0) < max_in and links.get(c[1]["url"]) != s["url"]]
        if not cands:
            continue
        cands.sort(key=lambda x: (-x[0], inbound.get(x[1]["url"], 0), _h(s["url"] + x[1]["url"])))
        d = cands[0][1]
        links[s["url"]] = d["url"]
        inbound[d["url"]] = inbound.get(d["url"], 0) + 1
    return links


def backfill(base, dry=False):
    idx = load(base)
    by_url = {a["url"]: a for a in idx}
    links = plan(idx)
    n = 0
    for src, dst in links.items():
        s, d = by_url[src], by_url[dst]
        if dry:
            print(f"{s['site']:17} {s['title'][:55]:55} -> {d['site']:17} {d['title'][:55]}")
            continue
        h = open(s["file"], encoding="utf-8").read()
        nh = insert(h, sentence(src, d))
        if nh != h:
            open(s["file"], "w", encoding="utf-8").write(nh)
            n += 1
    print(f"posts checked: {len(idx)}, links {'planned' if dry else 'added'}: {len(links) if dry else n}")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] in ("backfill", "dry"):
        backfill(sys.argv[2], dry=sys.argv[1] == "dry")
    else:
        print(__doc__)

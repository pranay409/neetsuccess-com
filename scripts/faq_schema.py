"""Add FAQPage structured data to articles that already answer questions.

Looks for question headings (<h2>/<h3> ending in "?") each followed by a <p> answer.
If a page has at least 2 and no FAQPage yet, a JSON-LD block is added before </head>.
Uses only text already on the page (no new claims). Safe to run again.

  python3 scripts/faq_schema.py        # all pages, prints changed files
"""
import glob
import html as htmllib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q_RE = re.compile(
    r"<h[23][^>]*>\s*(?:Q\d*\s*[:.]\s*)?(?P<q>[^<]{10,200}\?)\s*</h[23]>\s*"
    r"<p[^>]*>(?P<a>.*?)</p>", re.S | re.I)
MARK = "padhle-faq-schema"
# Padhle course boxes with a question as heading are adverts, not FAQs
ADVERT = re.compile(r"^(struggling|ready to|want to|need help|looking for)\b", re.I)


def _text(fragment):
    t = re.sub(r"<[^>]+>", " ", fragment)
    t = htmllib.unescape(re.sub(r"\s+", " ", t)).strip()
    return re.sub(r"^A\s*[:.]\s*", "", t)


def add_faq_schema(page):
    if "FAQPage" in page or "</head>" not in page:
        return page
    items, seen = [], set()
    for m in Q_RE.finditer(page):
        q, a = _text(m.group("q")), _text(m.group("a"))
        if len(a) < 30 or q.lower() in seen or (ADVERT.search(q) and re.search(r"padhle|aim720|guidance|mentor|our own course", a, re.I)):
            continue
        seen.add(q.lower())
        items.append({"@type": "Question", "name": q,
                      "acceptedAnswer": {"@type": "Answer", "text": a[:1000]}})
    if len(items) < 2:
        return page
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": items[:10]}
    block = (f'<script type="application/ld+json" id="{MARK}">'
             + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>\n")
    return page.replace("</head>", block + "</head>", 1)


def run():
    changed = []
    for f in sorted(glob.glob(os.path.join(ROOT, "*.html")) + glob.glob(os.path.join(ROOT, "articles", "*.html"))):
        with open(f, encoding="utf-8", errors="ignore") as fh:
            s = fh.read()
        new = add_faq_schema(s)
        if new != s:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(new)
            changed.append(os.path.relpath(f, ROOT))
    return changed


if __name__ == "__main__":
    for c in run():
        print(c)

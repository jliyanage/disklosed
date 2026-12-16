#!/usr/bin/env python3
"""Build the static site from data/posts/*.json into _site/ (index, one page per post, an RSS feed)."""
import datetime as dt
import html
import json
import os
import shutil
from pathlib import Path

from common import ROOT, all_posts

OUT = ROOT / "_site"
SITE_TITLE = os.environ.get("SITE_TITLE", "disklosed")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
NEWSLETTER = os.environ.get("BUTTONDOWN_USERNAME", "").strip()  # repo variable; signup form is hidden until set
e = html.escape

CSS = """
:root{--bg:#0b1020;--panel:#151c38;--line:#2a3566;--tx:#e8ecf8;--mut:#8b95b8;--red:#ff4d5e;--amb:#ffb547;--grn:#35d39a;--blu:#5b8cff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.55 Inter,system-ui,-apple-system,Segoe UI,sans-serif}
a{color:var(--blu)}main{max-width:820px;margin:0 auto;padding:28px 18px 60px}
header.site{display:flex;justify-content:space-between;align-items:baseline;gap:12px;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:22px}
header.site h1{font-size:22px;margin:0}header.site h1 a{color:var(--tx);text-decoration:none}header.site p{margin:0;color:var(--mut);font-size:14px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0 0 14px}
.card h2{font-size:18px;margin:6px 0 6px;line-height:1.3}.card h2 a{color:var(--tx);text-decoration:none}.card h2 a:hover{text-decoration:underline}
.meta{color:var(--mut);font-size:13px;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}
.tag{display:inline-block;border-radius:999px;padding:1px 9px;font-size:12px;font-weight:600;border:1px solid var(--line)}
.critical{background:#ff4d5e22;color:var(--red);border-color:#ff4d5e66}.high{background:#ffb54722;color:var(--amb);border-color:#ffb54766}
.medium{background:#5b8cff22;color:var(--blu);border-color:#5b8cff66}.low,.unknown{color:var(--mut)}
.itw{background:#ff4d5e;color:#fff;border-color:#ff4d5e}.cve{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--tx)}
.tldr{margin:6px 0 0}.do{margin:10px 0 0;padding:8px 12px;border-left:3px solid var(--grn);background:#35d39a12}
ul.kp{margin:10px 0 0;padding-left:20px;color:#cfd5ea}video{width:100%;border-radius:10px;margin:14px 0 4px;background:#000}
.empty{color:var(--mut)}
.signup{background:linear-gradient(135deg,#151c38,#1b1640);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0 0 22px}
.signup h3{margin:0 0 4px;font-size:16px}.signup p{margin:0 0 10px;color:var(--mut);font-size:14px}
.signup form{display:flex;gap:8px;flex-wrap:wrap}.signup input[type=email]{flex:1;min-width:200px;padding:9px 12px;border-radius:8px;border:1px solid var(--line);background:#0b1020;color:var(--tx);font:inherit}
.signup button{padding:9px 16px;border-radius:8px;border:0;background:var(--red);color:#fff;font-weight:600;font:inherit;cursor:pointer}
.brand{letter-spacing:-.5px}.brand b{color:var(--red)}footer{margin-top:40px;color:var(--mut);font-size:13px}
"""


def page(title, body, depth=0, data=None):
    """HTML shell. The plain markup inside #root is the no-JavaScript fallback; the React app in
    site/ (Animate UI, Stars background) replaces it using the JSON in #page-data."""
    up = "../" * depth
    blob = ""
    if data is not None:
        data = {**data, "base": up or "./", "newsletter": NEWSLETTER, "repo": REPO}
        blob = ('<script id="page-data" type="application/json">'
                + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"
                + f'<script type="module" src="{up}assets/app.js"></script>')
    return f"""<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>
<meta name="description" content="Security vendors' vulnerability write-ups, boiled down to a line or two.">
<link rel="alternate" type="application/rss+xml" title="{e(SITE_TITLE)}" href="{up}feed.xml">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Crect width=%2732%27 height=%2732%27 rx=%277%27 fill=%27%2305070f%27/%3E%3Ctext x=%2716%27 y=%2723%27 font-family=%27Arial%27 font-weight=%27700%27 font-size=%2720%27 text-anchor=%27middle%27 fill=%27%23ff4d5e%27%3Ek%3C/text%3E%3C/svg%3E">
<link rel="stylesheet" href="{up}assets/app.css">
<style>{CSS}</style></head><body><div id="root"><main>
<header class="site"><h1 class="brand"><a href="{up}index.html">{brand()}</a></h1><p>Vendor vulnerability write-ups, boiled down</p></header>
{body}
<footer>Summaries are written automatically by Claude from each vendor's post and can be wrong. Always check the original before acting.
{f' · <a href="https://github.com/{e(REPO)}">Source</a>' if REPO else ''} · <a href="{up}feed.xml">RSS</a></footer>
</main></div>{blob}</body></html>"""


def brand():
    t = e(SITE_TITLE)
    return t.replace("k", "<b>k</b>", 1) if SITE_TITLE == "disklosed" else t


def signup():
    if not NEWSLETTER:
        return ""
    u = e(NEWSLETTER)
    return f"""<section class="signup"><h3>The weekly disklosed digest</h3>
<p>Every vulnerability write-up from the week, boiled down to a line or two. One email, every Monday morning.</p>
<form action="https://buttondown.com/api/emails/embed-subscribe/{u}" method="post" target="_blank">
<input type="email" name="email" placeholder="you@example.com" required aria-label="Email address">
<input type="hidden" value="1" name="embed"><button type="submit">Subscribe</button></form></section>"""


def safe_url(u):
    return u if isinstance(u, str) and u.startswith(("https://", "http://")) else "#"


def badges(p):
    s = p.get("summary") or {}
    out = []
    sev = s.get("severity", "unknown")
    if sev != "unknown":
        out.append(f'<span class="tag {e(sev)}">{e(sev.upper())}</span>')
    if s.get("exploited") == "yes":
        out.append('<span class="tag itw">EXPLOITED</span>')
    out += [f'<span class="cve">{e(c)}</span>' for c in s.get("cves", [])[:4]]
    if p.get("video"):
        out.append('<span class="tag">▶ video</span>')
    return " ".join(out)


def meta(p):
    d = (p.get("published") or "")[:10]
    return f'<div class="meta"><span>{e(d)}</span><span>{e(p.get("vendor", ""))}</span>{badges(p)}</div>'


def headline(p):
    return (p.get("summary") or {}).get("headline") or p.get("title") or p["url"]


def post_html(p):
    s = p.get("summary") or {}
    kp = "".join(f"<li>{e(k)}</li>" for k in s.get("key_points", []))
    v = p.get("video")
    vid = ""
    if v and v.get("url"):
        vid = (f'<video controls preload="none" src="{e(safe_url(v["url"]))}"></video>'
               f'<div class="meta">Narrated explainer, {int(v.get("seconds", 0)) // 60}:{int(v.get("seconds", 0)) % 60:02d} · '
               f'<a href="{e(safe_url(v["url"]))}">download MP4</a></div>')
    body = f"""<article class="card">{meta(p)}<h2>{e(headline(p))}</h2>
{f'<p class="tldr">{e(s["tldr"])}</p>' if s.get("tldr") else ''}
{f'<p class="do"><strong>Do:</strong> {e(s["what_to_do"])}</p>' if s.get("what_to_do") else ''}
{f'<ul class="kp">{kp}</ul>' if kp else ''}
{vid}
<p class="meta">Source: <a href="{e(safe_url(p["url"]))}" rel="noopener">{e(p.get("title") or p["url"])}</a></p></article>
{signup()}"""
    return page(headline(p), body, depth=1, data={"page": "post", "posts": [p]})


def index_html(posts):
    cards = []
    for p in posts:
        s = p.get("summary") or {}
        cards.append(f"""<article class="card">{meta(p)}<h2><a href="posts/{e(p['id'])}.html">{e(headline(p))}</a></h2>
{f'<p class="tldr">{e(s["tldr"])}</p>' if s.get("tldr") else ''}</article>""")
    body = signup() + ("\n".join(cards) or '<p class="empty">No posts yet. The feed poller runs every six hours.</p>')
    brief = [{k: v for k, v in p.items() if k not in ("added",)} | {"added": p.get("added")} for p in posts[:300]]
    for b in brief:
        if b.get("summary"):
            b["summary"] = {k: b["summary"].get(k) for k in ("headline", "cves", "severity", "exploited", "tldr")}
    return page(SITE_TITLE, body, data={"page": "index", "posts": brief})


def rss(posts, base):
    items = []
    for p in posts[:50]:
        s = p.get("summary") or {}
        link = f"{base}posts/{p['id']}.html"
        try:
            pub = dt.datetime.fromisoformat(p["published"].replace("Z", "+00:00")).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            pub = ""
        items.append(f"<item><title>{e(headline(p))}</title><link>{e(link)}</link><guid>{e(link)}</guid>"
                     f"<pubDate>{pub}</pubDate><description>{e(s.get('tldr', ''))}</description></item>")
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{e(SITE_TITLE)}</title>'
            f"<link>{e(base)}</link><description>Minimal CVE summaries</description>{''.join(items)}</channel></rss>")


def main():
    posts = sorted(all_posts(), key=lambda p: p.get("published", ""), reverse=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "posts").mkdir(parents=True)
    (OUT / ".nojekyll").write_text("")
    (OUT / "index.html").write_text(index_html(posts))
    for p in posts:
        (OUT / "posts" / f"{p['id']}.html").write_text(post_html(p))
    owner, _, name = REPO.partition("/")
    base = os.environ.get("SITE_URL") or (f"https://{owner.lower()}.github.io/{name}/" if REPO else "./")
    (OUT / "feed.xml").write_text(rss(posts, base))
    print(f"built {len(posts)} posts into {OUT}")


if __name__ == "__main__":
    main()

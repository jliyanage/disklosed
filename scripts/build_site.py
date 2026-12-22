#!/usr/bin/env python3
"""Build the static site from data/posts/*.json into _site/ (index, one page per post, an RSS feed)."""
import datetime as dt
import html
import json
import os
import shutil
from pathlib import Path

from common import CATEGORIES, ROOT, all_posts
from grouping import batch_summary, flaw_type, links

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
section h3{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--red);margin:22px 0 6px}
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
        data = {**data, "base": up or "./", "newsletter": NEWSLETTER, "repo": REPO, "categories": CATEGORIES}
        blob = ('<script id="page-data" type="application/json">'
                + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"
                + f'<script type="module" src="{up}assets/app.js"></script>')
    return f"""<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>
<meta name="description" content="Security vendors' vulnerability write-ups, boiled down to a line or two.">
<link rel="alternate" type="application/rss+xml" title="{e(SITE_TITLE)}" href="{up}feed.xml">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Crect width=%2732%27 height=%2732%27 rx=%277%27 fill=%27%2305070f%27/%3E%3Ctext x=%2716%27 y=%2723%27 font-family=%27Arial%27 font-weight=%27700%27 font-size=%2720%27 text-anchor=%27middle%27 fill=%27%23ff4d5e%27%3Ek%3C/text%3E%3C/svg%3E">
<link rel="stylesheet" href="{up}assets/app.css">
<style data-fallback>{CSS}</style></head><body><div id="root"><main>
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
    if p.get("kev"):
        out.append('<span class="tag high">CISA KEV</span>')
    out += [f'<span class="cve">{e(c)}</span>' for c in s.get("cves", [])[:4]]
    if p.get("video"):
        out.append('<span class="tag">▶ video</span>')
    return " ".join(out)


def meta(p):
    d = (p.get("published") or "")[:10]
    return f'<div class="meta"><span>{e(d)}</span><span>{e(p.get("vendor", ""))}</span>{badges(p)}</div>'


def headline(p):
    return (p.get("summary") or {}).get("headline") or p.get("title") or p["url"]


def ul(items):
    items = [i for i in (items or []) if i]
    return f'<ul class="kp">{"".join(f"<li>{e(i)}</li>" for i in items)}</ul>' if items else ""


def sections(s):
    """The six parts, same order as the explainer videos. Parts the post had nothing on are skipped."""
    out = []
    f, v, sp, h = s.get("flaw") or {}, s.get("vector") or {}, s.get("speed") or {}, s.get("hunt") or {}
    if f.get("summary") or f.get("name"):
        bits = " · ".join(x for x in [f"CVSS {f['score']}" if f.get("score") else "", f.get("cwe", "")] if x)
        out.append(("The flaw", f'<p><strong>{e(f.get("name", ""))}</strong>{" · " + e(bits) if bits else ""}</p><p>{e(f.get("summary", ""))}</p>'))
    if v.get("summary") or v.get("affected"):
        aff = f'<p class="meta">Affected</p>{ul(v.get("affected"))}' if v.get("affected") else ""
        safe_ = f'<p class="meta">Not affected</p>{ul(v.get("not_affected"))}' if v.get("not_affected") else ""
        chips = " ".join(f'<span class="tag">{e(c)}</span>' for c in v.get("conditions", []))
        out.append(("What it does", f'<p>{e(v.get("summary", ""))}</p><p>{chips}</p>{aff}{safe_}'))
    if sp.get("summary") or sp.get("facts"):
        out.append(("How fast it was exploited", f'<p>{e(sp.get("summary", ""))}</p>{ul(sp.get("facts"))}'))
    if s.get("chain"):
        steps = "".join(f"<li>{e(x)}</li>" for x in s["chain"])
        out.append(("Attack chain", f'<ol class="kp">{steps}</ol>'))
    cards = s.get("prevention") or []
    if cards:
        html_ = "".join(f'<p><strong>{e(c.get("title", ""))}</strong>{" <span class=tag>general hardening</span>" if c.get("general") else ""}</p>{ul(c.get("items"))}' for c in cards)
        out.append(("Prevention", html_))
    if h.get("indicators") or h.get("if_compromised"):
        out.append(("What to hunt for", f'{ul(h.get("indicators"))}<p class="do">{e(h.get("if_compromised", ""))}</p>'))
    return "".join(f'<section><h3>{i + 1:02d} · {e(t)}</h3>{b}</section>' for i, (t, b) in enumerate(out))


def post_html(p, related=(), batch=False):
    s = p.get("summary") or {}
    rel = ""
    if related:
        refs = " · ".join(f'<a href="{e(r["id"])}.html">{e(r["label"])}</a>' for r in related)
        rel = f'<p class="meta">{"Related flaws" if batch else "Also covered by"}: {refs}</p>'
    v = p.get("video")
    vid = ""
    if v and v.get("url"):
        vid = (f'<video controls preload="none" src="{e(safe_url(v["url"]))}"></video>'
               f'<div class="meta">Narrated explainer, {int(v.get("seconds", 0)) // 60}:{int(v.get("seconds", 0)) % 60:02d} · '
               f'<a href="{e(safe_url(v["url"]))}">download MP4</a></div>')
    legacy = ul(s.get("key_points")) if not s.get("flaw") else ""  # posts written before the six-part format
    body = f"""<article class="card">{meta(p)}<h2>{e(headline(p))}</h2>
{f'<p class="tldr">{e(s["tldr"])}</p>' if s.get("tldr") else ''}
{f'<p class="do"><strong>Do:</strong> {e(s["what_to_do"])}</p>' if s.get("what_to_do") else ''}
{vid}{sections(s)}{legacy}
<p class="meta">Source: <a href="{e(safe_url(p["url"]))}" rel="noopener">{e(p.get("title") or p["url"])}</a></p>{rel}</article>
{signup()}"""
    return page(headline(p), body, depth=1, data={"page": "post", "posts": [p], "related": list(related), "batch": batch})


SEV_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}


def member_label(m, batch):
    if m.get("source") != "kev":
        return m.get("vendor") or ""
    cve = " ".join((m.get("summary") or {}).get("cves", [])[:1])
    return f"{cve} {flaw_type(m)}" if batch else f"{m.get('vendor')} {cve}"


def group_posts(posts):
    """Merge related posts into one entry (union-find over the pairs from grouping.links).
    An entry covering more than one vendor shows the vendor as "Multiple". An entry made only of
    CISA KEV listings for different CVEs is a "batch": it is titled for the product, not for one flaw."""
    parent = list(range(len(posts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in links(posts):
        parent[find(i)] = find(j)
    buckets = {}
    for i, p in enumerate(posts):
        buckets.setdefault(find(i), []).append(p)
    groups = []
    for members in buckets.values():
        members.sort(key=lambda p: p.get("published", ""), reverse=True)
        if len(members) == 1:
            groups.append(members[0] | {"members": []})
            continue
        sums = [m.get("summary") or {} for m in members]
        # lead = the most severe write-up, newest first among equals
        lead = min(members, key=lambda m: SEV_RANK.get((m.get("summary") or {}).get("severity", "unknown"), 4))
        lsum = lead.get("summary") or {}
        cves = []
        for sm in sums:
            cves += [c for c in sm.get("cves", []) if c not in cves]
        vendors = {m.get("vendor") for m in members}
        batch = all(m.get("source") == "kev" for m in members)
        if batch:
            lsum = {**lsum, **batch_summary(members)}
        groups.append({
            "id": lead["id"], "url": lead["url"], "title": lead.get("title"),
            "vendor": "Multiple" if len(vendors) > 1 else members[0].get("vendor"),
            "published": members[0].get("published"), "added": max(m.get("added") or "" for m in members),
            "video": next((m["video"] for m in members if m.get("video")), None),
            "kev": [k for m in members for k in m.get("kev", [])] or None,
            "categories": [c for c in CATEGORIES if any(c in m.get("categories", []) for m in members)],
            "summary": {**lsum, "cves": cves,
                        "severity": min((sm.get("severity", "unknown") for sm in sums), key=lambda x: SEV_RANK.get(x, 4)),
                        "exploited": "yes" if any(sm.get("exploited") == "yes" for sm in sums) else lsum.get("exploited", "unknown")},
            "batch": batch,
            "members": [{"id": m["id"], "vendor": m.get("vendor"), "title": m.get("title"),
                         "label": member_label(m, batch), "published": m.get("published")} for m in members],
        })
    groups.sort(key=lambda g: g.get("published", ""), reverse=True)
    return groups


def index_html(posts):
    groups = group_posts(posts)
    cards = []
    for g in groups:
        s = g.get("summary") or {}
        also = ""
        if g["members"]:
            refs = " · ".join(f'<a href="posts/{e(m["id"])}.html">{e(m["label"])}</a>' for m in g["members"])
            also = f'<p class="meta">{len(g["members"])} {"flaws" if g["batch"] else "write-ups"}: {refs}</p>'
        cards.append(f"""<article class="card">{meta(g)}<h2><a href="posts/{e(g['id'])}.html">{e(headline(g))}</a></h2>
{f'<p class="tldr">{e(s["tldr"])}</p>' if s.get("tldr") else ''}{also}</article>""")
    body = signup() + ("\n".join(cards) or '<p class="empty">No posts yet. The feed poller runs every six hours.</p>')
    brief = []
    for g in groups:
        b = {k: v for k, v in g.items() if k != "summary"}
        b["summary"] = {k: (g.get("summary") or {}).get(k) for k in ("headline", "cves", "severity", "exploited", "tldr", "what_to_do", "product")}
        brief.append(b)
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
    related, shared, batched = {}, {}, set()
    for g in group_posts(posts):
        for m in g["members"]:
            related[m["id"]] = [x for x in g["members"] if x["id"] != m["id"]]
            if g["batch"]:
                batched.add(m["id"])
            if g.get("video"):
                shared[m["id"]] = g["video"]
    for p in posts:
        # write-ups of the same finding share one video, so show it on every one of their pages
        if not p.get("video") and p["id"] in shared:
            p = p | {"video": shared[p["id"]]}
        (OUT / "posts" / f"{p['id']}.html").write_text(post_html(p, related.get(p["id"], ()), p["id"] in batched))
    owner, _, name = REPO.partition("/")
    base = os.environ.get("SITE_URL") or (f"https://{owner.lower()}.github.io/{name}/" if REPO else "./")
    (OUT / "feed.xml").write_text(rss(posts, base))
    print(f"built {len(posts)} posts into {OUT}")


if __name__ == "__main__":
    main()

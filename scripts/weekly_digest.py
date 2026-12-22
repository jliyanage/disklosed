#!/usr/bin/env python3
"""Build the weekly digest of the past 7 days' summaries and send it through Buttondown.

Without BUTTONDOWN_API_KEY (or with --dry-run) it only prints the email.
Each sent digest is saved to data/digests/<ISO week>.md so a re-run never sends twice.
Optional sponsor block: put Markdown in sponsor.md at the repo root and it is added near the top.
"""
import argparse
import datetime as dt
import os

import requests

from build_site import group_posts
from common import ROOT, all_posts

DIGESTS = ROOT / "data" / "digests"
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}


def site_base():
    if os.environ.get("SITE_URL"):
        return os.environ["SITE_URL"].rstrip("/") + "/"
    owner, _, name = os.environ.get("GITHUB_REPOSITORY", "jliyanage/disklosed").partition("/")
    return f"https://{owner.lower()}.github.io/{name}/"


def parse(ts):
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def build(now):
    since = now - dt.timedelta(days=7)
    posts = [p for p in all_posts() if p.get("summary") and (parse(p.get("added", "")) or now) >= since]
    posts = group_posts(posts)  # one entry per finding, vendor "Multiple" when several wrote about it
    posts.sort(key=lambda p: (p["summary"].get("exploited") != "yes",
                              SEV_ORDER.get(p["summary"].get("severity", "unknown"), 4), p.get("published", "")))
    if not posts:
        return None, None
    base = site_base()
    year, week, _ = now.isocalendar()
    size = [len(p["members"]) if p.get("batch") else 1 for p in posts]  # a batch entry covers several flaws
    n, n_itw = sum(size), sum(k for k, p in zip(size, posts) if p["summary"].get("exploited") == "yes")
    subject = f"disklosed weekly: {n} vulnerabilit{'y' if n == 1 else 'ies'}" + \
              (f", {n_itw} exploited in the wild" if n_itw else "") + f" (week {week})"
    lines = [f"Here's what security vendors disclosed this week, boiled down. "
             f"Full summaries and explainer videos are on [disklosed]({base}).", ""]
    sponsor = ROOT / "sponsor.md"
    if sponsor.exists() and sponsor.read_text().strip():
        lines += ["---", "", "**Sponsor**", "", sponsor.read_text().strip(), "", "---", ""]
    for p in posts:
        s = p["summary"]
        tags = []
        if s.get("severity") not in (None, "unknown"):
            tags.append(s["severity"].upper())
        if s.get("exploited") == "yes":
            tags.append("EXPLOITED")
        tags += s.get("cves", [])[:3]
        page = f"{base}posts/{p['id']}.html"
        lines += [f"### [{s.get('headline') or p.get('title')}]({page})", ""]
        if tags:
            lines += [f"`{' · '.join(tags)}` · {p.get('vendor', '')}", ""]
        if s.get("tldr"):
            lines += [s["tldr"], ""]
        if s.get("what_to_do"):
            lines += [f"**Do:** {s['what_to_do']}", ""]
        if p.get("members"):
            lines += [("Flaws: " if p.get("batch") else "Write-ups: ") + " · ".join(f"[{m['label']}]({base}posts/{m['id']}.html)" for m in p["members"]), ""]
        if p.get("video"):
            lines += [f"▶ [Watch the explainer]({page})", ""]
    lines += ["---", "", "Summaries are written automatically from each vendor's post and can be wrong. "
              "Check the original before acting."]
    return f"{year}-W{week:02d}", (subject, "\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="send even if this week's digest was already sent")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    key, email = build(now)
    if not email:
        print("no new summaries this week; nothing to send")
        return
    subject, body = email
    out = DIGESTS / f"{key}.md"
    print(f"# {subject}\n\n{body}\n")
    api_key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
    if a.dry_run or not api_key:
        print("dry run: not sent" + ("" if api_key else " (no BUTTONDOWN_API_KEY)"))
        return
    if out.exists() and not a.force:
        print(f"{key} was already sent; use --force to send again")
        return
    r = requests.post("https://api.buttondown.com/v1/emails", timeout=60,
                      headers={"Authorization": f"Token {api_key}", "X-Buttondown-Live-Dangerously": "true"},
                      json={"subject": subject, "body": body, "status": "about_to_send"})
    if r.status_code >= 300:
        raise SystemExit(f"Buttondown refused the email ({r.status_code}): {r.text[:500]}")
    DIGESTS.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# {subject}\n\n{body}\n")
    print(f"sent {key} via Buttondown (id {r.json().get('id')})")


if __name__ == "__main__":
    main()

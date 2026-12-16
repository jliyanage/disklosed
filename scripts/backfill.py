#!/usr/bin/env python3
"""Backfill older vendor posts back to a start date, in batches.

Pages back through each feed where the platform allows it (WordPress `?paged=N`, Ghost `/rss/N/`),
keeps entries published on or after --since, and summarises the ones not done yet, newest first.
--count-only lists what would be summarised without using any Claude usage.
"""
import argparse
from urllib.parse import urlsplit

import yaml

from common import ROOT, SEEN, load_json, norm_url, save_json
from poll_feeds import KEYWORDS, entry_date, fetch_feed, process_entry
from sitemap_archive import archive_entries

DONE = {"skipped", "irrelevant", "declined"}


def page_urls(url, n):
    """Candidate URLs for page n (n >= 2) of a feed."""
    path = urlsplit(url).path.rstrip("/")
    if path.endswith("/feed") or path.endswith("/blog/feed"):
        return [f"{url}{'&' if '?' in url else '?'}paged={n}"]           # WordPress
    if path.endswith("/rss"):
        return [f"{url.rstrip('/')}/{n}/"]                                # Ghost
    return []                                                             # no known pagination


def collect(url, since, max_pages):
    entries, links = [], set()
    for n in range(1, max_pages + 1):
        urls = [url] if n == 1 else page_urls(url, n)
        if not urls:
            break
        try:
            feed = fetch_feed(urls[0])
        except Exception:
            break
        new = [e for e in feed.entries if e.get("link") and e["link"] not in links]
        if not new:
            break
        for e in new:
            links.add(e["link"])
        entries += new
        if min(entry_date(e) for e in new) < since:
            break
    reached = min((entry_date(e) for e in entries), default="")
    return [e for e in entries if entry_date(e) >= since], reached


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-10-01")
    ap.add_argument("--limit", type=int, default=40, help="most summaries in this run")
    ap.add_argument("--max-pages", type=int, default=15)
    ap.add_argument("--count-only", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "feeds.yml").read_text())
    seen = load_json(SEEN, {"feeds": {}, "urls": {}})
    todo, total_kw = [], 0
    for f in cfg["feeds"]:
        entries, reached = collect(f["url"], a.since, a.max_pages)
        if f.get("archive") and (not reached or reached[:10] > a.since):
            have = {norm_url(e["link"]) for e in entries}
            extra = [e for e in archive_entries(f["archive"], a.since) if norm_url(e["link"]) not in have]
            print(f"  {f['name']}: sitemap added {len(extra)} older posts")
            entries += extra
            reached = min([reached] + [entry_date(e) for e in extra]) if extra else reached
        pending = [e for e in entries if seen["urls"].get(norm_url(e["link"]), "backlog") == "backlog"]
        likely = [e for e in pending if KEYWORDS.search(f"{e.get('title', '')} {e.get('summary', '')}")]
        total_kw += len(likely)
        short = "" if reached and reached[:10] <= a.since else f" (feed only reaches back to {reached[:10] or '?'})"
        print(f"{f['name']}: {len(entries)} posts since {a.since}, {len(pending)} not done, "
              f"{len(likely)} look like vulnerability posts{short}")
        todo += [(f["name"], e) for e in pending]
    print(f"TOTAL: {total_kw} likely summaries to write")
    if a.count_only:
        return
    todo.sort(key=lambda x: entry_date(x[1]), reverse=True)
    added = 0
    for name, e in todo:
        if added >= a.limit:
            print(f"batch limit of {a.limit} reached; run again for the rest")
            break
        r = process_entry(name, e, seen, need_kw=True, backfill=True)
        added += r == "added"
        if added and added % 5 == 0:
            save_json(SEEN, seen)  # keep progress if the job is cut short
    save_json(SEEN, seen)
    left = sum(1 for _, e in todo if seen["urls"].get(norm_url(e["link"]), "backlog") == "backlog"
               and KEYWORDS.search(f"{e.get('title', '')} {e.get('summary', '')}"))
    print(f"done: {added} backfilled, about {left} left")


if __name__ == "__main__":
    main()

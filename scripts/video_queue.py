#!/usr/bin/env python3
"""List critical findings that still have no explainer video, newest first.

Posts are grouped the same way the site groups them (scripts/grouping.py), so a finding covered by
several write-ups gets one video, and a group where any write-up already has a video is skipped.
For each group the source is the most severe vendor write-up (not a CISA KEV stub), newest first.
Groups whose video failed MAX_ATTEMPTS times are left alone until someone clears `video_failed`.

Usage: video_queue.py [--limit N]   -> prints one URL per line (and urls=<space separated> to $GITHUB_OUTPUT)
       video_queue.py --failed URL  -> records a failed attempt on that post
"""
import argparse
import os

from build_site import SEV_RANK, group_posts
from common import POSTS, all_posts, find_post_by_url, now_iso, save_json

MAX_ATTEMPTS = 3


def pending():
    posts = all_posts()
    by_id = {p["id"]: p for p in posts}
    todo = []
    for g in group_posts(posts):
        if (g.get("summary") or {}).get("severity") != "critical" or g.get("video"):
            continue
        members = [by_id[m["id"]] for m in g["members"]] or [by_id[g["id"]]]
        if any((m.get("video_failed") or {}).get("count", 0) >= MAX_ATTEMPTS for m in members):
            continue
        sources = [m for m in members if m.get("source") != "kev" and m.get("url", "").startswith("http")]
        if not sources:
            continue
        lead = min(sources, key=lambda m: (SEV_RANK.get((m.get("summary") or {}).get("severity", "unknown"), 4),
                                           -_ts(m.get("published"))))
        todo.append((g.get("published") or "", lead["url"]))
    todo.sort(reverse=True)
    return [u for _, u in todo]


def _ts(s):
    return int("".join(ch for ch in (s or "") if ch.isdigit())[:14] or 0)


def record_failure(url):
    p = find_post_by_url(url)
    if not p:
        return
    f = p.get("video_failed") or {}
    p["video_failed"] = {"count": f.get("count", 0) + 1, "last": now_iso()}
    save_json(POSTS / f"{p['id']}.json", p)
    print(f"recorded failure {p['video_failed']['count']} for {p['id']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--failed")
    a = ap.parse_args()
    if a.failed:
        return record_failure(a.failed)
    urls = pending()
    print(f"{len(urls)} critical finding(s) without a video", file=__import__("sys").stderr)
    if a.limit:
        urls = urls[:a.limit]
    for u in urls:
        print(u)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"urls={' '.join(urls)}\ncount={len(urls)}\n")


if __name__ == "__main__":
    main()

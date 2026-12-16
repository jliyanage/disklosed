#!/usr/bin/env python3
"""Poll the vendor RSS feeds in feeds.yml, summarise new vulnerability posts with Claude, save them as data/posts/*.json."""
import calendar
import re
import sys
import time

import feedparser
import requests
import yaml

from common import (ROOT, POSTS, SEEN, UA, Refused, fetch_article, load_json, make_id, norm_url,
                    now_iso, save_json, summarise)

KEYWORDS = re.compile(r"CVE-\d{4}-\d{4,}|vulnerab|exploit|zero[- ]?day|0-day|\bRCE\b|remote code execution|"
                      r"advisory|bypass|injection|privilege escalation|patch tuesday|\bflaw\b|"
                      r"compromis|malicious|supply[- ]chain|backdoor|hijack|typosquat|exfiltrat", re.I)


def entry_date(e):
    for k in ("published_parsed", "updated_parsed"):
        if e.get(k):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(calendar.timegm(e[k])))
    return now_iso()


def fetch_feed(url):
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    return feedparser.parse(r.content)


def process_entry(name, e, seen, need_kw=True, backfill=False):
    """Summarise one feed entry if it is new and relevant. Returns "added", "skipped" or "retry"."""
    link = e.get("link")
    if not link:
        return "skipped"
    key = norm_url(link)
    blurb = f"{e.get('title', '')} {re.sub('<[^>]+>', ' ', e.get('summary', ''))}"
    if need_kw and not KEYWORDS.search(blurb):
        seen["urls"][key] = "skipped"
        return "skipped"
    title = e.get("title", link)
    print(f"  + {title}")
    try:
        _, text = fetch_article(link)
    except Exception as ex:
        print(f"    article fetch failed ({ex}); using the feed text")
        text = re.sub("<[^>]+>", " ", (e.get("content") or [{}])[0].get("value", "") or e.get("summary", ""))
    try:
        s = summarise(title, text, link)
    except Refused as ex:
        print(f"    model declined ({ex}); skipped")
        seen["urls"][key] = "declined"
        return "skipped"
    except Exception as ex:
        print(f"    summary failed ({ex}); will retry next run")
        return "retry"
    if not s.get("relevant"):
        print("    not a vulnerability post; skipped")
        seen["urls"][key] = "irrelevant"
        return "skipped"
    date = entry_date(e)
    pid = make_id(link, s["headline"] or title, date)
    # backfilled posts count as added on their publish date, so they don't flood "this week" or the digest
    save_json(POSTS / f"{pid}.json", {
        "id": pid, "url": link, "title": title, "vendor": name, "published": date,
        "added": date if backfill else now_iso(), "summary": s, "video": None,
        **({"backfill": True} if backfill else {}),
    })
    seen["urls"][key] = pid
    return "added"


def main():
    cfg = yaml.safe_load((ROOT / "feeds.yml").read_text())
    st = cfg.get("settings", {})
    budget = int(st.get("max_new_per_run", 8))
    first_n = int(st.get("first_run_per_feed", 2))
    need_kw = bool(st.get("require_keywords", True))
    seen = load_json(SEEN, {"feeds": {}, "urls": {}})
    added = 0

    for f in cfg["feeds"]:
        name, url = f["name"], f["url"]
        try:
            feed = fetch_feed(url)
        except Exception as ex:
            print(f"! {name}: feed failed ({ex})")
            continue
        entries = sorted(feed.entries, key=entry_date, reverse=True)
        first_time = url not in seen["feeds"]
        seen["feeds"][url] = now_iso()
        print(f"{name}: {len(entries)} entries{' (first run)' if first_time else ''}")
        for i, e in enumerate(entries):
            link = e.get("link")
            if not link or norm_url(link) in seen["urls"]:
                continue
            if first_time and i >= first_n:
                seen["urls"][norm_url(link)] = "backlog"  # left for scripts/backfill.py
                continue
            if added >= budget:
                print(f"  budget of {budget} reached; the rest wait for the next run")
                break
            if process_entry(name, e, seen, need_kw) == "added":
                added += 1

    save_json(SEEN, seen)
    print(f"done: {added} new summaries")


if __name__ == "__main__":
    sys.exit(main())

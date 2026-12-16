#!/usr/bin/env python3
"""Rewrite existing posts' summaries with the current prompt (e.g. after the format changes).

Usage: resummarise.py [--all] [--limit N]
By default only posts still in the old format (no six-part "flaw" section) are redone.
"""
import argparse
import json

from common import POSTS, Refused, fetch_article, save_json, summarise


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="redo every post, not just old-format ones")
    ap.add_argument("--limit", type=int, default=50)
    a = ap.parse_args()
    done = 0
    for path in sorted(POSTS.glob("*.json"), reverse=True):
        post = json.loads(path.read_text())
        if not a.all and (post.get("summary") or {}).get("flaw"):
            continue
        if done >= a.limit:
            print(f"limit of {a.limit} reached; run again for the rest")
            break
        print(f"- {post['id']}")
        try:
            title, text = fetch_article(post["url"])
            s = summarise(post.get("title") or title, text, post["url"])
        except Refused as ex:
            print(f"    model declined ({ex}); left as is")
            continue
        except Exception as ex:
            print(f"    failed ({ex}); left as is")
            continue
        post["summary"] = s
        save_json(path, post)
        done += 1
    print(f"done: {done} posts rewritten")


if __name__ == "__main__":
    main()

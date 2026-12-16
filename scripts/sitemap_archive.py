"""Find older blog posts from a site's sitemap, for feeds whose RSS only holds recent items.

Returns feed-like entries (link, title, summary, published_parsed) for pages under `prefix`
published on or after `since`. Uses only HTTP requests, no Claude usage.
"""
import re
import time
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from common import UA

H = {"User-Agent": UA}


def _get(url):
    r = requests.get(url, headers=H, timeout=30)
    r.raise_for_status()
    return r


def _sitemaps(site):
    found = []
    try:
        found = re.findall(r"(?im)^sitemap:\s*(\S+)", _get(f"{site}/robots.txt").text)
    except Exception:
        pass
    return found or [f"{site}/sitemap.xml", f"{site}/sitemap_index.xml"]


def _walk(url, prefix, since, depth=0, out=None, budget=None):
    out = {} if out is None else out
    budget = budget if budget is not None else [60]  # max sitemap files fetched
    if budget[0] <= 0 or depth > 3:
        return out
    budget[0] -= 1
    try:
        xml = BeautifulSoup(_get(url).content, "xml")
    except Exception as ex:
        print(f"    sitemap {url}: {type(ex).__name__}: {ex}"[:200])
        return out
    for sm in xml.find_all("sitemap"):
        loc = sm.find("loc").text.strip() if sm.find("loc") else ""
        lastmod = (sm.find("lastmod").text.strip() if sm.find("lastmod") else "")[:10]
        if lastmod and lastmod < since:
            continue  # nothing in this child changed since the cut-off
        name = loc.lower()
        if any(k in name for k in ("blog", "post", "article", "news", "research", "sitemap")):
            _walk(loc, prefix, since, depth + 1, out, budget)
    for u in xml.find_all("url"):
        loc = u.find("loc").text.strip() if u.find("loc") else ""
        lastmod = (u.find("lastmod").text.strip() if u.find("lastmod") else "")[:10]
        if loc.startswith(prefix) and loc.rstrip("/") != prefix.rstrip("/") and (not lastmod or lastmod >= since):
            out[loc] = lastmod
    return out


def _page_meta(url):
    soup = BeautifulSoup(_get(url).text, "html.parser")
    def meta(*names):
        for n in names:
            t = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if t and t.get("content"):
                return t["content"].strip()
        return ""
    title = meta("og:title") or (soup.title.string.strip() if soup.title and soup.title.string else url)
    date = meta("article:published_time", "datePublished", "publish-date", "date")
    if not date:
        tag = soup.find("time", attrs={"datetime": True})
        date = tag["datetime"] if tag else ""
    if not date:
        m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', str(soup))
        date = m.group(1) if m else ""
    return title, meta("og:description", "description"), date[:10]


def archive_entries(prefix, since, max_pages=150):
    site = "{0.scheme}://{0.netloc}".format(urlsplit(prefix))
    urls = {}
    for sm in _sitemaps(site):
        _walk(sm, prefix, since, out=urls)
    print(f"    sitemaps {_sitemaps(site)[:3]} -> {len(urls)} URLs under {prefix}")
    entries = []
    for url in sorted(urls, key=lambda u: urls[u], reverse=True)[:max_pages]:
        try:
            title, desc, date = _page_meta(url)
        except Exception:
            continue
        date = date or urls[url]
        if not date or date < since:
            continue
        try:
            ts = time.strptime(date[:10], "%Y-%m-%d")
        except ValueError:
            continue
        entries.append({"link": url, "title": title, "summary": desc, "published_parsed": ts})
    return entries

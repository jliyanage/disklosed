"""Shared helpers: fetching posts, calling Claude, reading and writing post records."""
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "data" / "posts"
SPECS = ROOT / "data" / "specs"
SEEN = ROOT / "data" / "seen.json"

SUMMARY_MODEL = os.environ.get("SUMMARY_MODEL", "claude-haiku-5-5")
SPEC_MODEL = os.environ.get("SPEC_MODEL", "claude-haiku-5-5")
UA = "Mozilla/5.0 (compatible; cve-explainer-bot/1.0; +https://github.com)"
MAX_ARTICLE_CHARS = 80_000


# ------------------------------------------------------------------ urls, ids, files
def norm_url(u: str) -> str:
    """Drop fragments, tracking params and trailing slashes so the same post is recognised twice."""
    p = urlsplit(u.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(("utm_", "mc_", "fbclid", "gclid"))]
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, urlencode(q), ""))


def slugify(s: str, n: int = 60) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:n].rstrip("-") or "post"


def make_id(url: str, title: str, date: str) -> str:
    h = hashlib.sha1(norm_url(url).encode()).hexdigest()[:6]
    return f"{date[:10]}-{slugify(title, 50)}-{h}"


def load_json(p: Path, default):
    return json.loads(p.read_text()) if p.exists() else default


def save_json(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def all_posts():
    return [json.loads(p.read_text()) for p in sorted(POSTS.glob("*.json"))]


def find_post_by_url(url: str):
    n = norm_url(url)
    for p in all_posts():
        if norm_url(p["url"]) == n:
            return p
    return None


def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


# ------------------------------------------------------------------ fetching
def fetch_article(url: str):
    """Return (title, plain text) of a blog post. Raises on HTTP errors."""
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    title = (soup.find("meta", property="og:title") or {}).get("content") or (soup.title.string if soup.title else "") or url
    for t in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe"]):
        t.decompose()
    body = soup.find("article") or soup.find("main") or soup.body or soup
    text = re.sub(r"\n\s*\n+", "\n\n", body.get_text("\n", strip=True))
    return title.strip(), text


# ------------------------------------------------------------------ Claude
_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    return _client


class Refused(Exception):
    pass


def ask_json(model, system, user, schema=None, effort="low", max_tokens=16000):
    """One Messages call that returns parsed JSON. With a schema, output is constrained to it."""
    kw = {"output_config": {"effort": effort}}
    if schema:
        kw["output_config"]["format"] = {"type": "json_schema", "schema": schema}
    with client().messages.stream(model=model, max_tokens=max_tokens, system=system,
                                  messages=[{"role": "user", "content": user}], **kw) as s:
        msg = s.get_final_message()
    if msg.stop_reason == "refusal":
        raise Refused(getattr(msg, "stop_details", None))
    if msg.stop_reason == "max_tokens":
        raise ValueError("response hit max_tokens")
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    u = msg.usage
    print(f"    [{model}] in={u.input_tokens} out={u.output_tokens}", flush=True)
    return json.loads(text)


SUMMARY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["relevant", "headline", "cves", "product", "severity", "exploited", "tldr", "what_to_do", "key_points"],
    "properties": {
        "relevant": {"type": "boolean"},
        "headline": {"type": "string"},
        "cves": {"type": "array", "items": {"type": "string"}},
        "product": {"type": "string"},
        "severity": {"type": "string", "enum": ["critical", "high", "medium", "low", "unknown"]},
        "exploited": {"type": "string", "enum": ["yes", "no", "unknown"]},
        "tldr": {"type": "string"},
        "what_to_do": {"type": "string"},
        "key_points": {"type": "array", "items": {"type": "string"}},
    },
}

SUMMARY_SYSTEM = """You write super minimal summaries of security vendor blog posts for busy defenders.
Rules:
- relevant: true only if the post is mainly about one or more specific software vulnerabilities (CVEs, advisories, exploitation of a flaw). Marketing, product news, generic threat-actor or malware reports with no specific flaw: false.
- headline: at most 70 characters, plain, names the product and the flaw type. No vendor marketing words.
- cves: every CVE ID the post names, exact, most important first. Empty if none.
- product: the affected product(s), short.
- severity: from the post's CVSS or rating; "unknown" if the post gives none.
- exploited: "yes" only if the post says it is exploited in the wild.
- tldr: one sentence, at most 30 words.
- what_to_do: one sentence, at most 25 words, concrete (patch to version X, disable Y).
- key_points: at most 3 items, each at most 15 words. Exact versions, numbers and dates from the post only.
- Every fact must come from the post. Never invent versions, scores or dates. British spelling."""


def summarise(title: str, text: str, url: str):
    if len(text) > MAX_ARTICLE_CHARS:
        print(f"    note: article is {len(text)} chars, sending the first {MAX_ARTICLE_CHARS}")
        text = text[:MAX_ARTICLE_CHARS]
    user = f"URL: {url}\nTitle: {title}\n\n<post>\n{text}\n</post>"
    return ask_json(SUMMARY_MODEL, SUMMARY_SYSTEM, user, schema=SUMMARY_SCHEMA, effort="low")

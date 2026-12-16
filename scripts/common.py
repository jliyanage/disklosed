"""Shared helpers: fetching posts, calling Claude, reading and writing post records."""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "data" / "posts"
SPECS = ROOT / "data" / "specs"
SEEN = ROOT / "data" / "seen.json"

SUMMARY_MODEL = os.environ.get("SUMMARY_MODEL", "claude-haiku-5-5")
SPEC_MODEL = os.environ.get("SPEC_MODEL", "claude-sonnet-5-5")
UA = "Mozilla/5.0 (compatible; disklosed-bot/1.0; +https://github.com)"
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
    return apply_categories(apply_kev([json.loads(p.read_text()) for p in sorted(POSTS.glob("*.json"))]))


# ------------------------------------------------------------------ categories
# id -> label. Claude tags new summaries from this list; older posts (and KEV-only entries)
# fall back to the keyword rules below, so nothing has to be re-summarised.
CATEGORIES = {
    "supply-chain": "Supply chain",
    "os": "Operating system",
    "rce": "RCE",
    "web": "Web apps",
    "edge": "Network & edge",
    "cloud": "Cloud & virtualisation",
    "identity": "Identity & auth",
    "privesc": "Privilege escalation",
    "ai": "AI & ML",
    "mobile": "Mobile",
    "browser": "Browser",
    "ics": "ICS / OT",
    "ransomware": "Ransomware",
}

_CAT_RULES = {
    "supply-chain": r"supply[- ]chain|\bnpm\b|pypi|rubygems|crates\.io|nuget|maven|typosquat|malicious (package|version|extension)|hijack|github actions? (workflow|compromise)|compromised ci/cd|ci/cd compromise|pipeline poisoning|vs ?code extension|compromised (package|maintainer)|dependency confusion|dependenc(y|ies)\b|transitive|open[- ]source (library|package|component|dependency)|third[- ]party (library|component|package)|\blibrary\b|\bgradle\b|maven central|go module|packagist|composer package|\bgem\b|\bpip\b|node\.js package|log4j|log4shell|xz utils|lodash|jackson-databind|spring framework|apache struts|commons-text|snakeyaml|protobuf|next\.js|react server components",
    "os": r"windows|linux kernel|\bkernel\b|macos|\bios\b(?! ?x[er]\b)|android|win32k|ntlm|\bclfs\b|smb|\blsass\b|\bsystemd\b|freebsd|openssh|glibc|sudo\b|polkit",
    "rce": r"remote code execution|\brce\b|code injection|command injection|arbitrary code|deserializ|cwe-(94|77|78|502)\b",
    "web": r"\bweb\b|wordpress|plugin|sql injection|\bsqli\b|\bxss\b|cross-site|\bssrf\b|php\b|apache|nginx|\biis\b|tomcat|sharepoint|exchange|confluence|jira|gitlab|cms\b|cwe-(79|89|918|22)\b|path traversal",
    "edge": r"fortinet|fortigate|fortios|ivanti|citrix|netscaler|palo alto|pan-os|globalprotect|sonicwall|juniper|cisco (asa|ios|ftd)|\bvpn\b|firewall|router|gateway|f5 big-ip|big-ip|zyxel|\bnas\b|load balancer|edge device",
    "cloud": r"\baws\b|azure|\bgcp\b|google cloud|kubernetes|\bk8s\b|container|docker|\biam\b|\bs3\b|entra|saas|cloud|vmware|esxi|vcenter|hypervisor|hyper-v|virtuali[sz]",
    "identity": r"authentication bypass|auth bypass|improper authentication|missing authentication|\\bsso\\b|\\bsaml\\b|oauth|credential (theft|stealing|harvest|leak|dump)|password|\\bmfa\\b|active directory|kerberos|entra id|okta|identity provider|session (fixation|hijack)|cwe-(287|288|290|294|306|384|798)\\b",
    "privesc": r"privilege escalation|elevation of privilege|escalat|\beop\b|\blpe\b|local privilege|root access|cwe-269\b",
    "ai": r"\bai\b|\bllm\b|machine learning|\bml\b|model context protocol|\bmcp\b|prompt injection|agentic|copilot|langchain|ollama|hugging ?face|pytorch|tensorflow",
    "mobile": r"android|\bios\b(?! ?x[er]\b)|iphone|ipad|mobile|\bapk\b",
    "browser": r"chrome|chromium|firefox|safari|webkit|\bv8\b|\bedge browser|browser",
    "ics": r"\bics\b|\bscada\b|\bplc\b|\bot\b|operational technology|siemens|schneider|rockwell|industrial|hmi\b|modbus",
    "ransomware": r"ransomware",
}
_CAT_RX = {k: re.compile(v, re.I) for k, v in _CAT_RULES.items()}


def _cat_text(p):
    s = p.get("summary") or {}
    f, v = s.get("flaw") or {}, s.get("vector") or {}
    bits = [p.get("title"), s.get("headline"), s.get("product"), s.get("tldr"),
            f.get("name"), f.get("cwe"), f.get("summary"), v.get("summary")]
    return " ".join(b for b in bits if isinstance(b, str))


def keyword_categories(p):
    text = _cat_text(p)
    return [k for k, rx in _CAT_RX.items() if rx.search(text)]


def apply_categories(posts):
    """p["categories"]: Claude's tags if the summary has them, else keyword rules. KEV ransomware use adds "ransomware"."""
    for p in posts:
        s = p.get("summary") or {}
        cats = [c for c in s.get("categories") or [] if c in CATEGORIES] or keyword_categories(p)
        if any(k.get("ransomware") for k in p.get("kev") or []) and "ransomware" not in cats:
            cats.append("ransomware")
        p["categories"] = cats
    return posts


def apply_kev(posts):
    """Mark posts whose CVEs are in CISA's KEV catalogue (data/kev.json, refreshed by scripts/kev.py)."""
    kev = load_json(ROOT / "data" / "kev.json", {}).get("cves", {})
    for p in posts:
        s = p.get("summary") or {}
        hits = [{"cve": c, **kev[c.strip().upper()]} for c in s.get("cves", []) if c.strip().upper() in kev]
        if hits:
            p["kev"] = hits
            s["exploited"] = "yes"
    return posts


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
# Calls go through the Claude Code CLI (`claude -p`), signed in with your Claude subscription via the
# CLAUDE_CODE_OAUTH_TOKEN secret (made with `claude setup-token`). No per-token API billing.
class Refused(Exception):
    pass


def ask_json(model, system, user, schema=None, effort="low", timeout=900):
    """One headless Claude Code call with no tools that returns parsed JSON (schema-validated when given)."""
    cmd = ["claude", "-p", "--model", model, "--system-prompt", system, "--tools", "",
           "--no-session-persistence", "--setting-sources", "", "--output-format", "json", "--effort", effort]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    r = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=timeout)
    try:
        res = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude CLI failed (exit {r.returncode}): {r.stderr.strip()[:500] or r.stdout[:500]}")
    if res.get("is_error"):
        msg = str(res.get("result", ""))
        if res.get("stop_reason") == "refusal" or "refus" in msg.lower():
            raise Refused(msg[:300])
        raise RuntimeError(f"claude CLI error: {msg[:500]}")
    print(f"    [{model}] {res.get('duration_ms', 0) / 1000:.0f}s", flush=True)
    if res.get("structured_output") is not None:
        return res["structured_output"]
    text = str(res.get("result", "")).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


STR = {"type": "string"}
LIST = {"type": "array", "items": {"type": "string"}}


def _obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


# Same six-part shape as the explainer videos (scripts/cvevideo.py): flaw, what it does, speed,
# attack chain, prevention, hunt. Empty strings/lists mean "the post has nothing on this".
SUMMARY_SCHEMA = _obj({
    "relevant": {"type": "boolean"},
    "headline": STR,
    "cves": LIST,
    "product": STR,
    "severity": {"type": "string", "enum": ["critical", "high", "medium", "low", "unknown"]},
    "exploited": {"type": "string", "enum": ["yes", "no", "unknown"]},
    "tldr": STR,
    "what_to_do": STR,
    "categories": {"type": "array", "items": {"type": "string", "enum": list(CATEGORIES)}},
    "flaw": _obj({"name": STR, "score": STR, "cwe": STR, "summary": STR}),
    "vector": _obj({"summary": STR, "conditions": LIST, "affected": LIST, "not_affected": LIST}),
    "speed": _obj({"summary": STR, "facts": LIST}),
    "chain": LIST,
    "prevention": {"type": "array", "items": _obj({
        "title": STR, "items": LIST, "general": {"type": "boolean"}})},
    "hunt": _obj({"indicators": LIST, "if_compromised": STR}),
})

SUMMARY_SYSTEM = """You turn a security vendor blog post into a short written explainer for busy defenders.
It follows the same six parts as our explainer videos. Be brief: the whole thing should read in under a minute.

Relevance:
- relevant: true only if the post is mainly about (a) one or more specific software vulnerabilities (CVEs, advisories, exploitation of a flaw) or (b) a specific software supply-chain compromise (malicious or hijacked package versions, compromised CI/CD, malicious extensions) that defenders must act on. Marketing, product news, "top N tools" lists, and generic threat-actor reports with no specific flaw or compromised component: false (fill the rest minimally).

Card fields (used on the front page and in the email):
- headline: at most 70 characters, plain, names the product and the flaw type. No vendor marketing words.
- cves: every CVE ID the post names, exact, most important first. Empty if none.
- product: the affected product(s) or package(s), with bad versions for compromises, short.
- severity: from the post's CVSS or rating; "unknown" if the post gives none.
- exploited: "yes" only if the post says it is exploited in the wild.
- tldr: one sentence, at most 30 words.
- what_to_do: one sentence, at most 25 words, concrete (patch to version X, disable Y).
- categories: every tag that fits, from: supply-chain (the main cause is a third-party package or library: a malicious or hijacked package, or a flaw in a common dependency from npm, PyPI, Maven/Gradle, NuGet, RubyGems, Go modules, crates.io and the like, such as Log4j; also compromised CI/CD and extensions), os (Windows, Linux, macOS, kernel and other OS components), rce (remote code execution), web (web apps, CMS, web servers and their plugins), edge (VPNs, firewalls, routers, gateways, other network appliances), cloud (cloud services, containers, Kubernetes, SaaS, hypervisors and virtualisation), identity (authentication, SSO, credentials, directory services), privesc (privilege escalation), ai (AI/ML tools, models, agents, MCP), mobile (Android, iOS), browser (web browsers and their engines), ics (industrial control / OT), ransomware (the post says ransomware groups use it). Usually 1 to 3.

The six parts:
1. flaw: name = the flaw's short name, or product plus flaw type if it has none. score = CVSS as written ("9.8") or "". cwe = e.g. "CWE-94 code injection" or "". summary = one sentence on what it is.
2. vector: summary = one or two sentences on how an attacker reaches and triggers it. conditions = up to 3 short chips such as "No authentication", "No user interaction", "Default install exploitable". affected / not_affected = exact versions or packages (up to 4 each).
3. speed: how fast exploitation started after disclosure. summary = one sentence; facts = up to 3 short numbers or times. Both empty if the post doesn't say.
4. chain: one observed attack chain, 3 to 6 short steps in order, each at most 15 words. Empty if the post shows none.
5. prevention: 2 or 3 cards in this order where they apply: "Patch", "Reduce exposure", "Limit blast radius". Each has up to 3 items of at most 12 words. Set general = true on a card whose advice is general hardening rather than from the post.
6. hunt: indicators = up to 5 concrete things to look for (paths, processes, domains, hashes, log patterns), exact from the post. if_compromised = one sentence starting "Assume compromise if" or similar, ending with what to rotate or rebuild.

Rules:
- Every fact must come from the post. Never invent versions, scores, dates, counts or indicators. Drop a part (empty) rather than guess.
- Vendor-neutral: never recommend the blog author's own products or services.
- British spelling. No marketing language."""


def summarise(title: str, text: str, url: str):
    if len(text) > MAX_ARTICLE_CHARS:
        print(f"    note: article is {len(text)} chars, sending the first {MAX_ARTICLE_CHARS}")
        text = text[:MAX_ARTICLE_CHARS]
    user = f"URL: {url}\nTitle: {title}\n\n<post>\n{text}\n</post>"
    return ask_json(SUMMARY_MODEL, SUMMARY_SYSTEM, user, schema=SUMMARY_SCHEMA, effort="medium")

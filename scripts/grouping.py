"""Rules that decide which posts belong in one entry on the site, in the digest and in the video queue.

Grouping is worked out from scratch on every build, so a new post joins its group as soon as it arrives.
Two posts are linked when any of these holds:
1. They share a main CVE (one of the first three a post lists).
2. Both are CISA KEV entries citing the same vendor advisory, added within ADVISORY_DAYS of each other.
3. Both are CISA KEV entries for the same product, added on the same day.
4. Neither names a CVE (supply-chain compromises and other intel), and both headlines and both product
   fields share a name, such as "litellm", within NAME_DAYS.
"""
import datetime as dt
import re
from urllib.parse import urlsplit

from common import norm_url

ADVISORY_DAYS = 30  # some "advisories" are living pages (release notes), so the link expires
NAME_DAYS = 45

# Reference hosts that every KEV entry cites, or that aren't an advisory for one release
_GENERIC_HOSTS = {"nvd.nist.gov", "cisa.gov", "www.cisa.gov"}
# Too broad for "same product, same day" to mean the flaws are related
_BROAD_PRODUCTS = re.compile(r"multiple |\b(windows|kernel|chromium|office|android|ios|macos)$", re.I)
# Words that turn up in unrelated supply-chain headlines and so don't identify an incident
_COMMON = set("""
a an and are as at by for from in into is its of on or that the to via with code data key keys token tokens
secret secrets credential credentials password passwords user users account accounts version versions
github gitlab actions action workflow workflows ci cd ci/cd cli api npm pypi docker ghcr nuget rubygems gem gems
maven crates.io packagist python node.js javascript java ruby php rust go windows macos linux
package packages library module modules image images extension extensions add-on add-ons addons plugin plugins
firefox chrome chromium browser cursor marketplace vs vscode mcp ai llm sdk server servers web app apps cloud
open source open-source software updater update updates repository repositories repo repos project projects
malicious malware compromise compromised trojanised hijacked injected stolen backdoor backdoored stealer worm
steal steals leak leaks leaked release releases supply-chain supply chain attack flaw flaws vulnerability
microsoft google apple amazon aws azure oracle security
""".split())


def _cves(p):
    return [c.strip().upper() for c in (p.get("summary") or {}).get("cves", [])]


def _date(p):
    try:
        return dt.date.fromisoformat((p.get("published") or "")[:10])
    except ValueError:
        return dt.date.min


def _advisories(p):
    out = set()
    for u in p.get("references") or []:
        parts = urlsplit(u)
        if parts.netloc.lower() not in _GENERIC_HOSTS and parts.path.strip("/"):  # a bare homepage says nothing
            out.add(norm_url(u))
    return out


def _names(text):
    out = set()
    for w in re.findall(r"@?[a-z0-9][a-z0-9@/._-]+", (text or "").lower()):
        for part in {w, w.rsplit("/", 1)[-1]}:  # "@scope/name" also counts as "name"
            part = part.strip(".-/")
            if len(part) > 2 and re.search("[a-z]", part) and not re.fullmatch(r"v?\d[\d.a-z-]*", part):
                out.add(part)
    return out - _COMMON


def _incident_names(p):
    s = p.get("summary") or {}
    return _names(s.get("headline")) & _names(s.get("product"))


def links(posts):
    """Yield index pairs of posts that belong together."""
    first = {}
    for i, p in enumerate(posts):
        # only a post's main CVEs (listed first) link it, so a big patch round-up can't chain unrelated flaws
        for c in _cves(p)[:3]:
            if c in first:
                yield i, first[c]
            else:
                first[c] = i

    kev = [(i, p, _advisories(p)) for i, p in enumerate(posts) if p.get("source") == "kev"]
    for n, (i, a, refs) in enumerate(kev):
        prod = (a.get("summary") or {}).get("product", "")
        for j, b, other in kev[n + 1:]:
            days = abs((_date(a) - _date(b)).days)
            same_product = prod and prod == (b.get("summary") or {}).get("product") and not _BROAD_PRODUCTS.search(prod)
            if (refs & other and days <= ADVISORY_DAYS) or (same_product and days == 0):
                yield i, j

    intel = [(i, p, _incident_names(p)) for i, p in enumerate(posts) if p.get("summary") and not _cves(p)]
    for n, (i, a, names) in enumerate(intel):
        for j, b, other in intel[n + 1:]:
            if names & other and abs((_date(a) - _date(b)).days) <= NAME_DAYS:
                yield i, j


# ------------------------------------------------------------------ wording for a batch of KEV entries
def flaw_type(p):
    """"Mitel MiCollab SQL Injection Vulnerability" -> "SQL Injection"."""
    s = p.get("summary") or {}
    name = (s.get("flaw") or {}).get("name") or s.get("headline") or ""
    name = re.sub(r"\s+Vulnerability$", "", name)
    product = s.get("product") or ""
    words = product.split()
    for prefix in (product, " ".join(words[1:])):  # CISA doubles some vendors: "Acronis Acronis Backup"
        if prefix and name.lower().startswith(prefix.lower() + " "):
            return name[len(prefix):].strip()
    return name


def batch_summary(members):
    """Headline, one-liner and advice for a group made only of KEV entries for different CVEs."""
    products = [(m.get("summary") or {}).get("product") or "" for m in members]
    product = max(sorted(set(products), key=len), key=products.count)
    words = product.split()
    if len(words) > 1 and words[0] == words[1]:
        product = " ".join(words[1:])
    types = []
    for m in members:
        t = flaw_type(m)
        if t not in types:
            types.append(t)
    dues = [(k["due"], n) for n, m in enumerate(members) for k in m.get("kev") or [] if k.get("due")]
    urgent = members[min(dues)[1]] if dues else members[0]
    return {
        "headline": f"{product}: {len(members)} exploited flaws",
        "tldr": f"CISA lists {len(members)} related {product} flaws as exploited: {'; '.join(types)}.",
        "what_to_do": (urgent.get("summary") or {}).get("what_to_do", ""),
        "product": product,
    }

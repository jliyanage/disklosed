#!/usr/bin/env python3
"""CISA Known Exploited Vulnerabilities (KEV) catalogue.

- Saves data/kev.json: every KEV CVE with the date CISA added it (used to flag posts as exploited).
- Creates a short entry in data/posts/ for each KEV CVE added since --since (default: settings.kev_since
  in feeds.yml). These are built straight from CISA's own text, so they use no Claude usage. When a vendor
  post covers the same CVE, the site groups them together.
"""
import argparse
import re

import requests
import yaml

from common import POSTS, ROOT, UA, load_json, now_iso, save_json

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_FILE = ROOT / "data" / "kev.json"


def kev_entry(v):
    cve = v["cveID"].strip().upper()
    date = v.get("dateAdded", "")[:10]
    name = (v.get("vulnerabilityName") or f"{v.get('vendorProject', '')} {v.get('product', '')}").strip()
    product = f"{v.get('vendorProject', '')} {v.get('product', '')}".strip()
    cwes = ", ".join(v.get("cwes") or [])
    action = (v.get("requiredAction") or "").strip()
    due = v.get("dueDate", "")
    ransomware = (v.get("knownRansomwareCampaignUse") or "").strip().lower() == "known"
    links = re.findall(r"https?://[^\s;]+", v.get("notes") or "")
    pid = f"{date}-kev-{cve.lower()}"
    return pid, {
        "id": pid,
        "url": f"https://nvd.nist.gov/vuln/detail/{cve}",
        "title": f"CISA KEV: {cve} {name}",
        "vendor": "CISA KEV",
        "source": "kev",
        "published": f"{date}T00:00:00Z",
        "added": f"{date}T00:00:00Z",
        "references": links[:5],
        "summary": {
            "relevant": True,
            "headline": name[:90],
            "cves": [cve],
            "product": product,
            "severity": "unknown",
            "exploited": "yes",
            "tldr": (v.get("shortDescription") or "").strip(),
            "what_to_do": action + (f" US federal agencies must do this by {due}." if due else ""),
            "flaw": {"name": name, "score": "", "cwe": cwes, "summary": (v.get("shortDescription") or "").strip()},
            "vector": {"summary": "", "conditions": [], "affected": [product] if product else [], "not_affected": []},
            "speed": {"summary": f"CISA added it to the Known Exploited Vulnerabilities catalogue on {date}"
                                 + (", and it is known to be used in ransomware campaigns." if ransomware else "."),
                      "facts": []},
            "chain": [],
            "prevention": [{"title": "Patch", "items": [action] if action else [], "general": False}],
            "hunt": {"indicators": [], "if_compromised": ""},
        },
        "video": None,
    }


def main():
    cfg = yaml.safe_load((ROOT / "feeds.yml").read_text())
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=str(cfg.get("settings", {}).get("kev_since", "2026-10-01")))
    a = ap.parse_args()
    r = requests.get(KEV_URL, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    vulns = r.json().get("vulnerabilities", [])
    index = {v["cveID"].strip().upper(): {"added": v.get("dateAdded", "")[:10], "due": v.get("dueDate", ""),
                                          "ransomware": (v.get("knownRansomwareCampaignUse") or "").lower() == "known"}
             for v in vulns if v.get("cveID")}
    old = load_json(KEV_FILE, {})
    if old.get("cves") != index:
        save_json(KEV_FILE, {"updated": now_iso(), "count": len(index), "cves": index})
    made = 0
    for v in vulns:
        if (v.get("dateAdded") or "")[:10] < a.since:
            continue
        pid, post = kev_entry(v)
        path = POSTS / f"{pid}.json"
        if not path.exists():
            save_json(path, post)
            made += 1
    print(f"KEV: {len(index)} CVEs in the catalogue, {made} new entries since {a.since}")


if __name__ == "__main__":
    main()

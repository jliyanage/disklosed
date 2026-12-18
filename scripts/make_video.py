#!/usr/bin/env python3
"""Blog URL -> narrated explainer MP4 (six-scene structure, ~3 min, 720p, captions burned in, Kokoro bf_emma voice).

Usage: make_video.py URL --kokoro-dir DIR [--out out/] [--voice bf_emma] [--spec existing.json]
Writes: out/<id>.mp4, data/specs/<id>.json, and creates or updates data/posts/<id>.json.
Prints key=value lines (and appends them to $GITHUB_OUTPUT when set).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import (POSTS, SPECS, SPEC_MODEL, Refused, ask_json, fetch_article, find_post_by_url, make_id,
                    now_iso, save_json, summarise, MAX_ARTICLE_CHARS)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cvevideo  # noqa: E402

SPEC_SYSTEM = """You turn a security blog post into the JSON spec for a narrated explainer video (about 3 minutes, six scenes).

Scene types, in this order:
| # | type | purpose | number of beats |
| 1 | title | name, CVE ID, severity gauge, CWE | 2 |
| 2 | vector | the attack vector as a diagram, then affected vs not-affected versions | 2 or 3 |
| 3 | speed | how fast exploitation started (panel kinds: clusters, timer, donut) | exactly the number of panels |
| 4 | timeline | one observed attack chain, step by step | exactly the number of steps (3 to 6) |
| 5 | cards | prevention: 2 or 3 cards (patch, reduce exposure, limit blast radius) | exactly the number of cards |
| 6 | hunt | indicators to hunt for, then "assume compromise, rotate" | (highest "beat" value used in data.hunt) + 3 |

The example below is a complete valid spec. Copy its exact field names and data shapes for each scene type.

Rules:
- A beat is one narrated sentence group with one on-screen caption. Every beat has "caption" (written text) and "spoken" (what text-to-speech says).
- If the post has no material for a scene (no timeline, no speed data), drop that scene rather than invent content. Never drop title, vector or cards.
- Every fact must trace to the post. Keep numbers, versions, KB IDs, paths and times exact. Never invent dates, counts or attribution.
- Advice that is general rather than from the post gets "tag": "general hardening" on its card.
- "spoken" respells for TTS: acronyms spaced out ("A S P dot net", "I I S", "C V E 2026, 1 4 2 7 4 8"), ".NET" as "dot net", file names read out ("default dot A S P X"). Each beat is one or two sentences, about 5 to 11 seconds spoken.
- Keep on-screen text short: headings and chips must fit their boxes (headings do not wrap). Bullets at most about 45 characters.
- Captions sit in their own subtitle band and must fit on two lines: at most about 150 characters each.
- If the post gives no CVSS score, set "score" to null in the title scene and give "stat" (a short headline figure, such as "281 CVEs" or "8 hours") and "stat_label" instead.
- Colours: "red", "amber", "green", "blue".
- "name" is the flaw's short name (or the product plus flaw type if it has none). "cve" is the main CVE ID or "No CVE yet".
- British spelling. Output only the JSON object, no commentary."""


def out(**kv):
    lines = "".join(f"{k}={v}\n" for k, v in kv.items())
    print(lines, end="")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(lines)


def layout_problems(spec):
    """Run the renderer's layout check (caption band kept clear, every string fits its box). Returns a list of problems."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "spec.json"
        p.write_text(json.dumps(spec))
        r = subprocess.run([sys.executable, str(HERE / "cvevideo.py"), "check", str(p)], capture_output=True, text=True)
    if r.returncode == 0:
        return []
    return [l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip() and not l.startswith(str(p))][:20] or ["check failed"]


def write_spec(title, text, url, attempts=3):
    example = (HERE / "spec.example.json").read_text()
    base = (f"<example_spec>\n{example}\n</example_spec>\n\nSource URL: {url}\nTitle: {title}\n\n"
            f"<post>\n{text[:MAX_ARTICLE_CHARS]}\n</post>\n\nWrite the spec JSON for this post.")
    msg, err, best = base, None, None
    for i in range(attempts):
        try:
            spec = ask_json(SPEC_MODEL, SPEC_SYSTEM, msg, effort="medium")
            spec["source"] = url
            cvevideo.check_spec(spec)
            probs = layout_problems(spec)
            if not probs:
                return spec, []
            if best is None or len(probs) < len(best[1]):
                best = (spec, probs)
            err = "layout check failed. Shorten the text it names (never drop facts):\n" + "\n".join(probs)
        except SystemExit as ex:  # check_spec reports problems via SystemExit
            err = str(ex)
        except (ValueError, KeyError, TypeError, RuntimeError) as ex:
            err = f"{type(ex).__name__}: {ex}"
        print(f"  spec attempt {i + 1} invalid: {err}")
        msg = base + f"\n\nYour previous spec was rejected: {err}\nFix that and output the full corrected JSON."
    if best:  # structurally valid, only some text is tight: render it rather than skip the video
        print(f"::warning::rendering with {len(best[1])} layout warnings")
        return best
    raise SystemExit(f"could not produce a valid spec: {err}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--kokoro-dir", required=True)
    ap.add_argument("--voice", default=os.environ.get("VOICE", "bf_emma"))
    ap.add_argument("--out", default="out")
    ap.add_argument("--spec", help="use this spec instead of asking Claude (for re-renders)")
    a = ap.parse_args()
    url = a.url.strip()
    if not url.startswith(("http://", "https://")):
        raise SystemExit(f"not a web URL: {url!r}")

    print(f"fetching {url}")
    title, text = fetch_article(url)
    post = find_post_by_url(url)
    if post is None:
        print("post is not on the site yet; summarising it")
        try:
            s = summarise(title, text, url)
        except Refused:
            s = None
        date = now_iso()
        pid = make_id(url, (s or {}).get("headline") or title, date)
        from urllib.parse import urlsplit
        post = {"id": pid, "url": url, "title": title, "vendor": urlsplit(url).netloc.removeprefix("www."),
                "published": date, "added": now_iso(), "summary": s, "video": None}
    pid = post["id"]

    if a.spec:
        spec = json.loads(Path(a.spec).read_text())
        cvevideo.check_spec(spec)
        layout = layout_problems(spec)
    else:
        print(f"writing video spec with {SPEC_MODEL}")
        spec, layout = write_spec(title, text, url)
    for l in layout:
        print(f"  layout: {l}")
    save_json(SPECS / f"{pid}.json", spec)

    work = Path(tempfile.mkdtemp(prefix="vid-"))
    specp = work / "spec.json"
    specp.write_text(json.dumps(spec))
    py = [sys.executable, str(HERE / "cvevideo.py")]
    kd = Path(a.kokoro_dir).resolve()   # narration runs in a temp dir, so a relative path would miss
    print(f"narrating with Kokoro voice {a.voice}")
    subprocess.run(py + ["kokoro", str(specp), "--model", str(kd / "kokoro-v1.0.onnx"),
                         "--voices", str(kd / "voices-v1.0.bin"), "--voice", a.voice], cwd=work, check=True)
    n = len(spec["scenes"])
    print(f"rendering {n} scenes")
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as ex:
        list(ex.map(lambda i: subprocess.run(py + ["render", str(specp), "timing.json", str(i)], cwd=work, check=True), range(n)))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    final = Path(a.out).resolve() / f"{pid}.mp4"
    subprocess.run(py + ["assemble", "audio/master.wav", str(final)], cwd=work, check=True)

    tag = f"video-{pid}"[:120]
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")
    secs = round(sum(map(sum, json.loads((work / "timing.json").read_text()))))
    post["video"] = {"url": f"https://github.com/{repo}/releases/download/{tag}/{final.name}",
                     "tag": tag, "seconds": secs, "voice": a.voice, "made": now_iso()}
    post.pop("video_failed", None)
    save_json(POSTS / f"{pid}.json", post)
    general = [c.get("title") or c.get("head") for s in spec["scenes"] if s["type"] == "cards"
               for c in s["data"].get("cards", []) if c.get("tag")]
    out(id=pid, tag=tag, file=str(final), seconds=secs, name=spec.get("name", pid),
        general_hardening="; ".join(str(g) for g in general if g) or "none", layout_warnings=len(layout))


if __name__ == "__main__":
    main()

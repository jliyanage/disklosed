# CVE Explainer

A static site (GitHub Pages) of super-minimal summaries of security vendors' vulnerability write-ups, plus narrated explainer videos on demand.

- **Every 6 hours** `Poll vendor feeds` reads the RSS feeds in [`feeds.yml`](feeds.yml), asks Claude Haiku (via Claude Code on your subscription) for a short summary of each new vulnerability post, commits it to `data/posts/`, and redeploys the site.
- **On demand** `Make explainer video` turns a blog URL into a ~3 minute 720p MP4 with burned-in captions, narrated by Kokoro TTS (voice `bf_emma`, UK English) on the Actions CPU. The video is attached to a GitHub Release and embedded on the post's page.

## One-time setup

1. **Secret**: run `claude setup-token` on your computer, then add the token as repository secret `CLAUDE_CODE_OAUTH_TOKEN` (Settings → Secrets and variables → Actions).
2. **Pages**: Settings → Pages → Build and deployment → Source: **GitHub Actions**.
3. **Label**: create an issue label named `video` (the issue form uses it).
4. Run **Actions → Poll vendor feeds → Run workflow** once to fill the site.

Site URL: `https://<owner>.github.io/cve-explainer/`

## Ask for a video

Either open an issue with the **Make an explainer video** form and paste the URL (only the repo owner's issues are acted on), or run **Actions → Make explainer video → Run workflow** with the URL. It takes about 5–10 minutes; the issue gets a comment with the link.

## Changing things

| What | Where |
|---|---|
| Which blogs are watched, cost caps | `feeds.yml` |
| Summary rules / model | `scripts/common.py` (`SUMMARY_SYSTEM`, `SUMMARY_MODEL`) |
| Video scenes, look, timing | `scripts/cvevideo.py`, `scripts/spec.example.json` |
| Video script rules / model | `scripts/make_video.py` (`SPEC_SYSTEM`), `SPEC_MODEL` |
| Voice | `VOICE` env or `--voice` (default `bf_emma`) |
| Site look | `scripts/build_site.py` |

To re-render a video after hand-editing its script, run `make_video.py URL --spec data/specs/<id>.json --kokoro-dir DIR` locally.

## Costs

Hosting, Actions minutes (public repo) and release storage are free. Claude calls run on your Claude subscription through Claude Code (`CLAUDE_CODE_OAUTH_TOKEN`), so there is no per-token bill; they count towards your plan's usage limits.

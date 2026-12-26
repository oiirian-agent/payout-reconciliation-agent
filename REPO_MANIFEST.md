# Public repo manifest (repo-ready, not pushed)

This directory is not a git repository yet. Nothing has been pushed
and no remote exists. When a public repo is approved, include only
the files below; `.gitignore` already excludes the rest.

## Include (public-safe after scan)

- `agent.py` — agent loop, mock model, tools, v1/v2 classifiers, tracing
- `fixtures.py` — 8 synthetic scenarios
- `tests/test_agent.py` — 20 tests (classifier + tracing contract)
- `generate_results.py` — regenerates `RESULTS.md` from actual runs
- `RESULTS.md` — local numbers + verified Sentry UI record
- `README.md` — overview, run commands, verified UI summary
- `REPO_MANIFEST.md` — this file
- `requirements.txt` — optional `sentry-sdk` for a real Sentry run
- `.env.example` — `SENTRY_DSN=` placeholder only, no real DSN
- `.gitignore`
- `screenshots/buggy-waterfall.png` — Sentry UI, cropped
- `screenshots/fixed-waterfall.png` — Sentry UI, cropped
- `screenshots/buggy-agent-activity.png` — Sentry UI, cropped
- `screenshots/fixed-agent-activity.png` — Sentry UI, cropped
- `screenshots/ai-agents-overview.png` — dashboard surface only;
  aggregates mix earlier runs, caption in the DEV draft says so
- `demo/demo.mp4` — 64s silent local demo
- `demo/make_demo.py` — demo builder (Pillow + ffmpeg, no DSN)
- `demo/README.md` — storyboard + rebuild command

## Exclude (never publish)

- `LOG.md` — internal log (in `.gitignore`)
- `DEV_POST_DRAFT.md` — draft with upload placeholders (in `.gitignore`)
- `screenshots/*-full.png` — uncropped, shows account initials/URL
  print artifacts (in `.gitignore`)
- `.env`, `.env.*` (except `.env.example`) — may hold a real DSN
- `.venv/`, `__pycache__/`, `*.pyc`, `traces/` — local artifacts
- Any DSN file outside this directory — never copy it in

## Before any push

1. Re-run `python3 -m unittest discover -s tests -v` (expect 20 OK).
2. Re-scan included files for email / wallet address / DSN /
   password / personal-target patterns; expect zero hits.
3. Confirm `git status` lists only the include set above.
4. Push only after explicit approval; no remote is configured.

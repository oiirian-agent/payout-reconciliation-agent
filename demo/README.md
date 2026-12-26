# Demo

`demo.mp4` — 64 seconds, 1280x720, silent. Built locally by
`make_demo.py` (Pillow + ffmpeg, no network, `SENTRY_DSN` stripped
from the child environment, synthetic fixtures only).

Storyboard:

1. Title: the bug in one line — held counted as landed, Spot == 0
   read as `STUCK_UNCREDITED` without checking the ledger,
   mismatches waved through. Mock/simulated labels on screen.
2. `python3 agent.py --mode buggy --scenario all` — real captured
   output, 5 MISS lines, correct 3/8, estimated tokens 2073,
   simulated cost $0.00175650.
3. `python3 agent.py --mode fixed --scenario all` — real captured
   output, correct 8/8, estimated tokens 2088, simulated cost
   $0.00177200.
4. `python3 -m unittest discover -s tests -v` — 20 tests, OK.
5. Sentry UI buggy waterfall screenshot (root 2.73 ms, 41 spans,
   16 chat + 24 tool spans, 3/8).
6. Sentry UI fixed Agent Activity screenshot (LLM Calls 16,
   Errors 0, Cost <$0.01, 8/8).
7. Closing numbers table (final rerun, per-trace UI numbers) and
   the mock/estimated/simulated disclosure.

Rebuild: `python3 demo/make_demo.py` (requires Pillow and ffmpeg).
No DSN, email, account chrome, or org settings appear in any frame;
screenshots are the cropped versions from `../screenshots/`.

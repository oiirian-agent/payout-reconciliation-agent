#!/usr/bin/env python3
"""Build demo/demo.mp4 locally: CLI buggy -> fixed -> tests -> Sentry shots.

No network, no DSN (SENTRY_DSN is stripped from the child env), synthetic
fixtures only, mock/simulated labels kept on screen. Requires Pillow + ffmpeg.
"""
import os, subprocess, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo" / "demo.mp4"
FRAMES = Path("/tmp/sentry-demo-frames")
W, H = 1280, 720
BG, FG, DIM, ACC, RED, GRN = "#11131a", "#e8eaf2", "#9aa0b5", "#8b7cf6", "#ff7a7a", "#7ae2a8"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def font(path, size):
    return ImageFont.truetype(path, size)

def run_cli(args):
    env = {k: v for k, v in os.environ.items() if k != "SENTRY_DSN"}
    r = subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    return r.stdout + r.stderr

def slide(title, lines, footer=None, title_color=FG):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=ACC)
    d.text((48, 36), title, font=font(SANS_B, 34), fill=title_color)
    y = 104
    for text, color, size in lines:
        for part in textwrap.wrap(text, width=104) or [""]:
            d.text((48, y), part, font=font(MONO, size), fill=color)
            y += size + 7
    if footer:
        d.text((48, H - 52), footer, font=font(MONO_B, 20), fill=ACC)
    return im

def scenario_lines(output):
    lines = []
    for raw in output.splitlines():
        if raw.startswith(("[OK", "[MISS")):
            ok = raw.startswith("[OK")
            body = " ".join(raw.split())
            # keep scenario + expected/predicted, drop token tail
            body = body.split(" tokens_in=")[0]
            lines.append((body, GRN if ok else RED, 17))
    tail = [l for l in output.splitlines()
            if l.startswith(("correct=", "tokens_estimated", "simulated_cost"))]
    lines.append(("", FG, 17))
    lines += [(l, FG, 17) for l in tail]
    return lines

def shot_slide(path, caption):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 8], fill=ACC)
    shot = Image.open(path).convert("RGB")
    shot.thumbnail((W - 420, H - 110))
    im.paste(shot, ((W - shot.width) // 2, 24))
    d.rectangle([0, H - 64, W, H], fill="#1a1d29")
    d.text((32, H - 46), caption, font=font(MONO_B, 19), fill=FG)
    return im

def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    buggy = run_cli(["agent.py", "--mode", "buggy", "--scenario", "all"])
    fixed = run_cli(["agent.py", "--mode", "fixed", "--scenario", "all"])
    tests = run_cli(["-m", "unittest", "discover", "-s", "tests", "-v"])
    assert "correct=3/8" in buggy and "correct=8/8" in fixed
    assert "Ran 20 tests" in tests and "\nOK" in tests
    test_names = [l.split(" (")[0] for l in tests.splitlines() if " ... ok" in l]
    slides = [
        (slide("My payout agent called landed money \"stuck\"", [
            ("Payout-reconciliation agent traced with Sentry Agent Tracing", DIM, 22),
            ("", FG, 22),
            ("Synthetic fixtures only. Model step is a labelled local mock", FG, 21),
            ("(mock-local-template) - no model API, nothing paid.", FG, 21),
            ("Tokens estimated, cost simulated on a stated mock price table.", FG, 21),
            ("", FG, 21),
            ("Bug: held counted as landed, Spot == 0 read as STUCK_UNCREDITED", RED, 21),
            ("without checking the ledger, mismatches waved through.", RED, 21),
        ], "buggy 3/8  ->  fixed 8/8"), 6),
        (slide("$ python3 agent.py --mode buggy --scenario all",
               scenario_lines(buggy),
               "v1: 5 misclassified - held/Spot-0/mismatch errors"), 10),
        (slide("$ python3 agent.py --mode fixed --scenario all",
               scenario_lines(fixed),
               "v2: ledger first, held never landed - 8/8"), 10),
        (slide("$ python3 -m unittest discover -s tests -v",
               [(f"ok  {n}", DIM, 16) for n in test_names] +
               [("", FG, 16), ("Ran 20 tests - OK", GRN, 20)],
               "tests assert classifier + tracing contract"), 8),
        (shot_slide(ROOT / "screenshots/buggy-waterfall.png",
                    "Sentry UI buggy: root 2.73ms, 41 spans, 16 chat + 24 tools, 3/8"), 8),
        (shot_slide(ROOT / "screenshots/fixed-agent-activity.png",
                    "Sentry UI fixed Agent Activity: LLM 16, Errors 0, Cost <$0.01, 8/8"), 8),
        (slide("What the traces showed (final rerun, Sentry UI)", [
            ("buggy  correct 3/8  root 2.73ms ok  spans 41  LLM 16  tools 24", RED, 20),
            ("       Total Tokens 2073  Cost <$0.01  exact simulated $0.00175650", FG, 20),
            ("fixed  correct 8/8  root 2.90ms ok  spans 41  LLM 16  tools 24", GRN, 20),
            ("       Total Tokens 2088  Cost <$0.01  exact simulated $0.00177200", FG, 20),
            ("", FG, 20),
            ("Agent Runs / Conversations / LLM Calls populated.", FG, 20),
            ("Mock model, estimated tokens, simulated cost - labelled as such.", DIM, 20),
            ("A balance is a snapshot; a ledger is a history.", ACC, 22),
        ], "synthetic data - no paid model call was made"), 7),
    ]
    concat = []
    for i, (im, dur) in enumerate(slides):
        p = FRAMES / f"slide-{i:02d}.png"
        im.save(p)
        concat.append(f"file '{p}'\nduration {dur}")
    concat.append(f"file '{FRAMES / f'slide-{len(slides)-1:02d}.png'}'")
    list_file = FRAMES / "concat.txt"
    list_file.write_text("\n".join(concat) + "\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                    "-preset", "medium", "-crf", "20", str(OUT)],
                   check=True, capture_output=True, text=True)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, "
          f"{sum(d for _, d in slides)}s, {len(slides)} slides)")

if __name__ == "__main__":
    main()

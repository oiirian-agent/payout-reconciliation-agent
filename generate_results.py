#!/usr/bin/env python3
"""Generate RESULTS.md from ACTUAL runs -- nothing here is hand-typed.

Runs the unittest suite and both agent modes (local, no DSN, so the trace
fallback is the labelled simulated/local JSON), captures their exact
output, and writes RESULTS.md. Re-run after any code change:

    python3 generate_results.py
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run_cmd(args: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("SENTRY_DSN", None)  # local run only; never send from here
    return subprocess.run(
        args, cwd=ROOT, env=env, capture_output=True, text=True, check=False
    )


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    tests = run_cmd([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    test_output = (tests.stdout + tests.stderr).strip()

    reports = {}
    human = {}
    for mode in ("buggy", "fixed"):
        proc = run_cmd(
            [sys.executable, "agent.py", "--mode", mode, "--scenario", "all", "--json"]
        )
        if proc.returncode != 0:
            print(proc.stdout, proc.stderr, file=sys.stderr)
            return proc.returncode
        reports[mode] = json.loads(proc.stdout)
        human_proc = run_cmd(
            [sys.executable, "agent.py", "--mode", mode, "--scenario", "all"]
        )
        human[mode] = human_proc.stdout.strip()

    def summary_row(mode: str) -> str:
        s = reports[mode]["summary"]
        return (
            f"| {mode} | {s['correct']}/{s['scenarios']} | {s['misclassified']} "
            f"| {s['accuracy']:.3f} | {s['input_tokens_estimated']} "
            f"| {s['output_tokens_estimated']} | {s['total_tokens_estimated']} "
            f"| {s['simulated_cost_usd']:.8f} "
            f"| {s['total_latency_ms_measured']} | {s['trace_mode']} |"
        )

    def scenario_rows(mode: str) -> str:
        rows = []
        for r in reports[mode]["results"]:
            rows.append(
                f"| {r['scenario_id']} | {r['expected']} | {r['predicted']} "
                f"| {'yes' if r['correct'] else 'NO'} "
                f"| {r['input_tokens_estimated']} | {r['output_tokens_estimated']} "
                f"| {r['simulated_cost_usd']:.8f} | {r['latency_ms_measured']} |"
            )
        return "\n".join(rows)

    buggy, fixed = reports["buggy"]["summary"], reports["fixed"]["summary"]
    content = f"""# Results — generated from actual local runs

Generated: {stamp} · Python {platform.python_version()} · `python3 generate_results.py`

> Scope of these numbers: **local runs with no `SENTRY_DSN`**, so traces are
> the labelled simulated/local JSON fallback, not Sentry traces. Fixtures,
> the mock model step, token counts (approximation `ceil(len(text)/4)`),
> and cost (mock price table: input ${buggy['mock_price_table_usd_per_1m_tokens']['input']:.2f} /
> output ${buggy['mock_price_table_usd_per_1m_tokens']['output']:.2f} per 1M tokens) are simulated.
> Classification outcomes and latency are real local measurements.
> Latency varies between runs; classification and token totals are
> deterministic. Estimated token totals are, by construction, the exact
> sum of `gen_ai.usage.*` across each run's 16 chat spans, so they
> reconcile with Sentry's sum over chat spans. Verified Sentry UI
> numbers from the first live run are recorded separately at the end
> of this file and are not mixed into the local tables above.

## Before / after summary

| mode | correct | misclassified | accuracy | input tokens (est.) | output tokens (est.) | total tokens (est.) | simulated cost USD | total latency ms (measured) | trace mode |
|---|---|---|---|---|---|---|---|---|---|
{summary_row('buggy')}
{summary_row('fixed')}

Buggy v1 misclassified {buggy['misclassified']} of {buggy['scenarios']} scenarios
(correct {buggy['correct']}/{buggy['scenarios']}); fixed v2 misclassified
{fixed['misclassified']} of {fixed['scenarios']} (correct
{fixed['correct']}/{fixed['scenarios']}). Token totals were
{buggy['total_tokens_estimated']} (buggy) vs {fixed['total_tokens_estimated']}
(fixed) estimated tokens, at a simulated cost of
${buggy['simulated_cost_usd']:.8f} vs ${fixed['simulated_cost_usd']:.8f}.
Input and output tokens differ slightly between modes because the
summarize chat call ingests the synthetic tool results plus the
classification label, and the mock summary text embeds that label;
label lengths differ between buggy and fixed predictions.

## Per-scenario: buggy v1

| scenario | expected | predicted | correct | tokens in (est.) | tokens out (est.) | simulated cost USD | latency ms |
|---|---|---|---|---|---|---|---|
{scenario_rows('buggy')}

## Per-scenario: fixed v2

| scenario | expected | predicted | correct | tokens in (est.) | tokens out (est.) | simulated cost USD | latency ms |
|---|---|---|---|---|---|---|---|
{scenario_rows('fixed')}

## Test suite (exact captured output, exit code {tests.returncode})

```text
{test_output}
```

## Raw CLI output: `python3 agent.py --mode buggy --scenario all`

```text
{human['buggy']}
```

## Raw CLI output: `python3 agent.py --mode fixed --scenario all`

```text
{human['fixed']}
```

## Verified Sentry UI numbers (first live instrumentation)

Read from the Sentry UI on 2026-12-26 02:20-02:23 WIB (UTC+7), before
the instrumentation fix described below. These are UI numbers, not
local numbers:

| mode | trace id | root duration | spans | correct | LLM calls | tool calls | Total Tokens (UI sum over chat spans) | Total Cost (UI) |
|---|---|---|---|---|---|---|---|---|
| buggy | `4901667f63dd4158812cd66a006605c6` | 2.35 ms | 41 | 3/8 | 16 | 24 | 1189 | — |
| fixed | `7fc7235cdd76435e90e4dbb60dda9dc6` | 2.68 ms | 41 | 8/8 | 16 | 24 | 1205 | — |

Agents overview at that check: LLM Calls by Model 32
(`mock-local-template`), Tokens Used 2394, Tool Calls 48. The chat
drawer showed model `mock-local-template` with per-call usage (one
example: 52 input + 44 output = 96), and tool drawers were readable.

Gaps found in that first instrumentation, and the fix applied after:

- Root was `agent.run` with no `gen_ai.agent.name`, so Agent Runs was
  empty. Root is now `gen_ai.invoke_agent` /
  `invoke_agent payout-reconciliation-agent` with
  `gen_ai.agent.name` on the root and every child span.
- No conversation id, so Conversations was empty. Each run now sets a
  synthetic per-run `gen_ai.conversation.id`
  (`synthetic-<mode>-<random>`) on every span and via
  `sentry_sdk.ai.set_conversation_id` when available.
- No `gen_ai.input.messages` / `gen_ai.output.messages`, so the LLM
  Calls tab / transcript was empty. Chat spans now carry synthetic
  `{{role, parts}}` JSON-string messages.
- No custom cost attributes and the mock model is unknown to Sentry
  pricing, so Estimated/Total Cost was empty. Chat spans now carry
  simulated `gen_ai.cost.input_tokens` / `output_tokens` /
  `total_tokens` from the stated mock price table, labelled
  `cost.simulated=true`. This is simulated arithmetic, never a bill.
- Root status was `unknown`; root and child spans now set status
  `ok` on success.
- Token discrepancy: the old root estimate (buggy 1801, fixed 1809)
  counted synthetic tool-result text that no chat span reported,
  while Sentry summed chat usage only (1189 / 1205). The summarize
  chat call now ingests the tool results in its input text, and run
  totals are exactly the sum of chat-span `gen_ai.usage.*` by
  construction (see the local tables above for the new totals).

A buggy+fixed rerun with the fixed instrumentation was sent to Sentry
after this change; its Agent Runs / Conversations / LLM Calls /
Estimated Cost widgets still require UI verification before any of
them are claimed. Rerun timestamps and local numbers are recorded in
the internal log and the DEV draft placeholders.
"""
    out = ROOT / "RESULTS.md"
    out.write_text(content, encoding="utf-8")
    print(f"wrote {out} (tests exit={tests.returncode}, "
          f"buggy correct={buggy['correct']}/{buggy['scenarios']}, "
          f"fixed correct={fixed['correct']}/{fixed['scenarios']})")
    return 0 if tests.returncode == 0 else tests.returncode


if __name__ == "__main__":
    raise SystemExit(main())

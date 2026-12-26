# Payout Reconciliation Agent — deposit vs Spot, traced

A small agent that answers the question every bounty/payout agent eventually
has to answer: **did the money actually land?**

Three surfaces can disagree:

1. an **on-chain deposit balance** (funds arrived at a deposit address),
2. a **Spot balance** (funds currently sitting in the exchange account), and
3. a **Spot ledger** (funds were credited — and may since have been spent
   or converted, legitimately returning Spot to 0).

Reading only surface 2 produces a classic false alarm: Spot is 0, so the
payout looks "stuck uncredited", when the ledger shows it was credited and
already spent. Counting `held` (pending, not landed) money as received
produces the opposite error. This project ships both the buggy logic and
the fix, with tests, so the failure is reproducible rather than anecdotal.

## The bug (v1) and the fix (v2)

`--mode buggy` is the original v1 classifier. It:

- adds `held` to received money (held ≠ landed),
- reads `spot_balance == 0` as `STUCK_UNCREDITED` without checking the
  ledger, so **credited-then-spent** is misreported as stuck, and
- calls any positive Spot balance `LANDED_CREDITED`, waving through
  amount mismatches and partial spends.

`--mode fixed` is v2. It never counts held as landed, checks ledger
credit/spend before interpreting Spot == 0, and distinguishes
`LANDED_CREDITED`, `CREDITED_THEN_SPENT`, `CREDITED_PARTIALLY_SPENT`,
`STUCK_UNCREDITED`, `HELD_NOT_LANDED`,
`LANDED_CREDITED_WITH_HELD_SEPARATE`, `AMOUNT_MISMATCH`, and `NO_PAYOUT`.

On the 8 synthetic scenarios in `fixtures.py`, v1 classifies 3/8 correctly
and v2 classifies 8/8. Those counts are enforced by the test suite and
captured from actual runs in `RESULTS.md` (regenerate it, don't trust this
sentence).

## Real vs simulated — read this first

| Piece | Status |
|---|---|
| Classification logic, bug, fix, tests | **Real** code, runs as shown |
| Wall-clock latency | **Real**, measured with `time.perf_counter()` |
| Fixture amounts / balances / ledger | **Simulated** — invented, no real addresses, tx hashes, emails, or names |
| "Model" step | **Mock** — deterministic local template function, labelled `[mock-model]`; no model API is called and nothing is paid for |
| Token counts | **Estimated** — transparent approximation `ceil(len(text)/4)`, min 1; not a real tokenizer |
| Dollar cost | **Simulated** — computed from the stated mock price table in `agent.py` (input $0.50 / output $1.50 per 1M tokens); these are invented round numbers, not any provider's prices |
| Trace without a DSN | **Simulated/local** — a JSON file under `traces/`, labelled as such; it is **not** a Sentry trace |
| Trace with `SENTRY_DSN` + `sentry-sdk` installed | **Real** Sentry Agent Tracing: root `gen_ai.invoke_agent` span (`invoke_agent payout-reconciliation-agent`), 16 `gen_ai.chat` + 24 `gen_ai.execute_tool` child spans per full run, synthetic conversation id, input/output messages, estimated usage, and simulated custom-cost attributes |

If `SENTRY_DSN` is set but `sentry-sdk` is not installed, the agent warns
on stderr, sends nothing, and falls back to the local trace — it never
claims a Sentry send that did not happen.

## Run it

Requires Python 3.10+. No dependencies for local mode (standard library
only).

```bash
cd sentry-challenge

# Buggy v1 over all synthetic scenarios
python3 agent.py --mode buggy --scenario all

# Fixed v2 over all synthetic scenarios
python3 agent.py --mode fixed --scenario all

# One scenario, machine-readable output
python3 agent.py --mode fixed --scenario credited_then_spent_spot_zero --json

# Tests (unittest; also collectable by pytest if installed)
python3 -m unittest discover -s tests -v

# Regenerate RESULTS.md from actual test + run output
python3 generate_results.py
```

Each run prints per-scenario expected vs predicted classification,
estimated input/output tokens, measured latency, a summary (correct /
misclassified / accuracy, token totals, simulated cost, total latency),
and writes the local trace JSON to `traces/local-trace-<mode>.json`
(override with `--trace-out PATH`) when no real Sentry transaction is sent.

## Run it with real Sentry tracing

```bash
pip install -r requirements.txt          # sentry-sdk, the only dependency
cp .env.example .env                     # then put your DSN in .env, or:
export SENTRY_DSN="https://<your-dsn>"   # never commit a real DSN
python3 agent.py --mode buggy --scenario all
python3 agent.py --mode fixed --scenario all
```

With a DSN set and the SDK installed, each run sends one real Sentry
trace following Sentry's manual Agent Tracing conventions:

- Root: op `gen_ai.invoke_agent`, name
  `invoke_agent payout-reconciliation-agent`,
  `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name`,
  a synthetic per-run `gen_ai.conversation.id`
  (`synthetic-<mode>-<random>`, also set via
  `sentry_sdk.ai.set_conversation_id` when the SDK provides it),
  input/output messages, status `ok`, and run totals as
  `agent.*_estimated` data.
- Per scenario (x8): `chat mock-local-template` (`gen_ai.chat`,
  provider `mock-local`, `model.mock=true`) ->
  `execute_tool fetch_onchain_deposit_balance` ->
  `execute_tool fetch_spot_ledger` ->
  `execute_tool classify_payout` (classification / expected / correct
  as span data) -> `chat mock-local-template`. Every child span also
  carries `gen_ai.agent.name` and the same conversation id.
- Chat spans carry synthetic `gen_ai.input.messages` /
  `gen_ai.output.messages` in the `{role, parts}` JSON-string format,
  `gen_ai.usage.input/output/total_tokens` (estimated), and simulated
  custom-cost attributes `gen_ai.cost.input_tokens` /
  `output_tokens` / `total_tokens` from the mock price table,
  labelled `cost.simulated=true`. Sentry cannot price the unknown
  mock model itself; these custom costs are simulated arithmetic,
  never a bill. Cost attributes live only on chat spans so dashboard
  cost sums are not double-counted, and the root deliberately does
  not carry `gen_ai.usage.*` for the same reason.
- Token reconciliation: the summarize chat call ingests the synthetic
  tool results, and run token totals are exactly the sum of
  `gen_ai.usage.*` across the run's chat spans, by construction. (The
  first live instrumentation counted tool-result text only in the
  root estimate -- 1801/1809 -- while Sentry summed chat usage only:
  1189/1205 in the UI. That discrepancy is documented in
  `RESULTS.md`.)

Verified in the Sentry UI (2026-12-26 02:26-02:29 WIB, UTC+7), final
rerun, per-trace numbers: buggy 3/8, root 2.73 ms status `ok`,
41 spans, 16 LLM + 24 tool calls, Total Tokens 2073, Total Cost
<$0.01 (exact simulated $0.00175650); fixed 8/8, root 2.90 ms,
41 spans, 16 + 24, Total Tokens 2088, Total Cost <$0.01 (exact
simulated $0.00177200). Agent Runs / Conversations / LLM Calls
surfaces populated. Dashboard aggregates mix earlier runs and are
not claimed as these two runs. Full record, including the first
instrumentation and the gaps it exposed, is at the end of
`RESULTS.md`; cropped UI screenshots are in `screenshots/`.

## Layout

- `agent.py` — agent loop, mock model step, tool calls, v1/v2 classifiers,
  token approximation, mock cost table, Sentry/local tracing, CLI
  (`--mode buggy|fixed`, `--scenario all|<id>`, `--json`, `--trace-out`).
- `fixtures.py` — 8 synthetic scenarios with expected classifications.
- `tests/test_agent.py` — proves v1 misclassifies (including
  credited-then-spent → stuck) and v2 classifies all 8 correctly.
- `generate_results.py` — runs the tests and both modes, writes
  `RESULTS.md` from the captured output (nothing hand-typed).
- `RESULTS.md` — generated local numbers + verified Sentry UI record.
- `screenshots/` — cropped Sentry UI shots of the final buggy/fixed
  runs (waterfall + Agent Activity) and the AI Agents overview.
- `demo/` — short local demo video + script/storyboard.
- `REPO_MANIFEST.md` — public-repo file manifest and exclusions.
- `.env.example` — `SENTRY_DSN=` placeholder only.
- `requirements.txt` — optional `sentry-sdk` for the real Sentry run.

## Limitations

- Fixtures are synthetic and tiny (8 hand-built cases); this proves the
  classification logic on those cases, not production payout handling.
- The model step is a mock, token counts are a character approximation,
  and cost is arithmetic on invented prices — useful for tracing shape,
  meaningless as a bill.
- Real exchange/chain integrations would need their own auth, pagination,
  fee/rounding handling, and partial-credit states beyond these fixtures.

# Results — generated from actual local runs

Generated: 2026-12-25 19:25:26 UTC · Python 3.12.3 · `python3 generate_results.py`

> Scope of these numbers: **local runs with no `SENTRY_DSN`**, so traces are
> the labelled simulated/local JSON fallback, not Sentry traces. Fixtures,
> the mock model step, token counts (approximation `ceil(len(text)/4)`),
> and cost (mock price table: input $0.50 /
> output $1.50 per 1M tokens) are simulated.
> Classification outcomes and latency are real local measurements.
> Latency varies between runs; classification and token totals are
> deterministic. Estimated token totals are, by construction, the exact
> sum of `gen_ai.usage.*` across each run's 16 chat spans, so they
> reconcile with Sentry's sum over chat spans. Verified Sentry UI
> numbers (first live run and final rerun) are recorded separately
> at the end of this file and are not mixed into the local tables
> above.

## Before / after summary

| mode | correct | misclassified | accuracy | input tokens (est.) | output tokens (est.) | total tokens (est.) | simulated cost USD | total latency ms (measured) | trace mode |
|---|---|---|---|---|---|---|---|---|---|
| buggy | 3/8 | 5 | 0.375 | 1353 | 720 | 2073 | 0.00175650 | 1.175 | local-simulated |
| fixed | 8/8 | 0 | 1.000 | 1360 | 728 | 2088 | 0.00177200 | 1.164 | local-simulated |

Buggy v1 misclassified 5 of 8 scenarios
(correct 3/8); fixed v2 misclassified
0 of 8 (correct
8/8). Token totals were
2073 (buggy) vs 2088
(fixed) estimated tokens, at a simulated cost of
$0.00175650 vs $0.00177200.
Input and output tokens differ slightly between modes because the
summarize chat call ingests the synthetic tool results plus the
classification label, and the mock summary text embeds that label;
label lengths differ between buggy and fixed predictions.

## Per-scenario: buggy v1

| scenario | expected | predicted | correct | tokens in (est.) | tokens out (est.) | simulated cost USD | latency ms |
|---|---|---|---|---|---|---|---|
| landed_credited_unspent | LANDED_CREDITED | LANDED_CREDITED | yes | 173 | 92 | 0.00022450 | 0.231 |
| credited_then_spent_spot_zero | CREDITED_THEN_SPENT | STUCK_UNCREDITED | NO | 179 | 95 | 0.00023200 | 0.143 |
| stuck_uncredited | STUCK_UNCREDITED | STUCK_UNCREDITED | yes | 166 | 88 | 0.00021500 | 0.158 |
| held_not_landed | HELD_NOT_LANDED | STUCK_UNCREDITED | NO | 165 | 88 | 0.00021450 | 0.126 |
| credited_partially_spent | CREDITED_PARTIALLY_SPENT | LANDED_CREDITED | NO | 174 | 92 | 0.00022500 | 0.109 |
| no_payout | NO_PAYOUT | NO_PAYOUT | yes | 157 | 84 | 0.00020450 | 0.1 |
| amount_mismatch | AMOUNT_MISMATCH | LANDED_CREDITED | NO | 165 | 88 | 0.00021450 | 0.109 |
| landed_plus_separate_held | LANDED_CREDITED_WITH_HELD_SEPARATE | LANDED_CREDITED | NO | 174 | 93 | 0.00022650 | 0.105 |

## Per-scenario: fixed v2

| scenario | expected | predicted | correct | tokens in (est.) | tokens out (est.) | simulated cost USD | latency ms |
|---|---|---|---|---|---|---|---|
| landed_credited_unspent | LANDED_CREDITED | LANDED_CREDITED | yes | 173 | 92 | 0.00022450 | 0.234 |
| credited_then_spent_spot_zero | CREDITED_THEN_SPENT | CREDITED_THEN_SPENT | yes | 179 | 96 | 0.00023350 | 0.143 |
| stuck_uncredited | STUCK_UNCREDITED | STUCK_UNCREDITED | yes | 166 | 88 | 0.00021500 | 0.123 |
| held_not_landed | HELD_NOT_LANDED | HELD_NOT_LANDED | yes | 165 | 88 | 0.00021450 | 0.104 |
| credited_partially_spent | CREDITED_PARTIALLY_SPENT | CREDITED_PARTIALLY_SPENT | yes | 176 | 94 | 0.00022900 | 0.105 |
| no_payout | NO_PAYOUT | NO_PAYOUT | yes | 157 | 84 | 0.00020450 | 0.117 |
| amount_mismatch | AMOUNT_MISMATCH | AMOUNT_MISMATCH | yes | 165 | 88 | 0.00021450 | 0.103 |
| landed_plus_separate_held | LANDED_CREDITED_WITH_HELD_SEPARATE | LANDED_CREDITED_WITH_HELD_SEPARATE | yes | 179 | 98 | 0.00023650 | 0.123 |

## Test suite (exact captured output, exit code 0)

```text
test_run_buggy_reports_misclassifications (test_agent.TestAccountingAndRun.test_run_buggy_reports_misclassifications) ... ok
test_run_without_dsn_uses_labelled_local_trace (test_agent.TestAccountingAndRun.test_run_without_dsn_uses_labelled_local_trace) ... ok
test_simulated_cost_uses_mock_price_table (test_agent.TestAccountingAndRun.test_simulated_cost_uses_mock_price_table) ... ok
test_single_scenario_run (test_agent.TestAccountingAndRun.test_single_scenario_run) ... ok
test_token_estimator_is_the_stated_approximation (test_agent.TestAccountingAndRun.test_token_estimator_is_the_stated_approximation) ... ok
test_token_totals_are_positive_and_consistent (test_agent.TestAccountingAndRun.test_token_totals_are_positive_and_consistent) ... ok
test_amount_mismatch_waved_through (test_agent.TestBuggyV1Misclassifies.test_amount_mismatch_waved_through) ... ok
test_buggy_accuracy_is_three_of_eight (test_agent.TestBuggyV1Misclassifies.test_buggy_accuracy_is_three_of_eight) ... ok
test_credited_then_spent_called_stuck (test_agent.TestBuggyV1Misclassifies.test_credited_then_spent_called_stuck) ... ok
test_held_only_called_stuck (test_agent.TestBuggyV1Misclassifies.test_held_only_called_stuck) ... ok
test_landed_plus_held_double_counted_as_plain_landed (test_agent.TestBuggyV1Misclassifies.test_landed_plus_held_double_counted_as_plain_landed) ... ok
test_partial_spend_waved_through (test_agent.TestBuggyV1Misclassifies.test_partial_spend_waved_through) ... ok
test_credited_then_spent_is_not_stuck (test_agent.TestFixedV2ClassifiesCorrectly.test_credited_then_spent_is_not_stuck) ... ok
test_every_scenario_matches_expected (test_agent.TestFixedV2ClassifiesCorrectly.test_every_scenario_matches_expected) ... ok
test_genuinely_stuck_is_still_stuck (test_agent.TestFixedV2ClassifiesCorrectly.test_genuinely_stuck_is_still_stuck) ... ok
test_held_is_never_landed (test_agent.TestFixedV2ClassifiesCorrectly.test_held_is_never_landed) ... ok
test_chat_spans_have_messages_usage_and_simulated_cost (test_agent.TestInstrumentationAttributes.test_chat_spans_have_messages_usage_and_simulated_cost) ... ok
test_every_span_carries_agent_conversation_and_ok_status (test_agent.TestInstrumentationAttributes.test_every_span_carries_agent_conversation_and_ok_status) ... ok
test_root_is_invoke_agent_with_agent_and_conversation (test_agent.TestInstrumentationAttributes.test_root_is_invoke_agent_with_agent_and_conversation) ... ok
test_run_tokens_equal_sum_of_chat_usage_both_modes (test_agent.TestInstrumentationAttributes.test_run_tokens_equal_sum_of_chat_usage_both_modes) ... ok

----------------------------------------------------------------------
Ran 20 tests in 0.024s

OK
```

## Raw CLI output: `python3 agent.py --mode buggy --scenario all`

```text
mode=buggy  trace_mode=local-simulated
agent=payout-reconciliation-agent  conversation_id=synthetic-buggy-9f26e6b03c13  chat_calls=16  tool_calls=24
fixtures/model/tokens/cost: SIMULATED  |  classification/latency: measured locally
----------------------------------------------------------------------------------------------------
[OK  ] landed_credited_unspent            expected=LANDED_CREDITED                        predicted=LANDED_CREDITED                        tokens_in=173 tokens_out=92 latency_ms=0.235
[MISS] credited_then_spent_spot_zero      expected=CREDITED_THEN_SPENT                    predicted=STUCK_UNCREDITED                       tokens_in=179 tokens_out=95 latency_ms=0.138
[OK  ] stuck_uncredited                   expected=STUCK_UNCREDITED                       predicted=STUCK_UNCREDITED                       tokens_in=166 tokens_out=88 latency_ms=0.121
[MISS] held_not_landed                    expected=HELD_NOT_LANDED                        predicted=STUCK_UNCREDITED                       tokens_in=165 tokens_out=88 latency_ms=0.108
[MISS] credited_partially_spent           expected=CREDITED_PARTIALLY_SPENT               predicted=LANDED_CREDITED                        tokens_in=174 tokens_out=92 latency_ms=0.101
[OK  ] no_payout                          expected=NO_PAYOUT                              predicted=NO_PAYOUT                              tokens_in=157 tokens_out=84 latency_ms=0.099
[MISS] amount_mismatch                    expected=AMOUNT_MISMATCH                        predicted=LANDED_CREDITED                        tokens_in=165 tokens_out=88 latency_ms=0.118
[MISS] landed_plus_separate_held          expected=LANDED_CREDITED_WITH_HELD_SEPARATE     predicted=LANDED_CREDITED                        tokens_in=174 tokens_out=93 latency_ms=0.104
----------------------------------------------------------------------------------------------------
correct=3/8 misclassified=5 accuracy=0.375
tokens_estimated: input=1353 output=720 total=2073 (ceil(len(text)/4) per text, minimum 1 (approximation))
simulated_cost_usd=0.00175650 (mock price table {'input': 0.5, 'output': 1.5} USD per 1M tokens; no paid model call was made)
total_latency_ms_measured=1.124
local_trace=traces/local-trace-buggy.json [simulated/local (NOT a Sentry trace)]
```

## Raw CLI output: `python3 agent.py --mode fixed --scenario all`

```text
mode=fixed  trace_mode=local-simulated
agent=payout-reconciliation-agent  conversation_id=synthetic-fixed-cc7a2f5ccee0  chat_calls=16  tool_calls=24
fixtures/model/tokens/cost: SIMULATED  |  classification/latency: measured locally
----------------------------------------------------------------------------------------------------
[OK  ] landed_credited_unspent            expected=LANDED_CREDITED                        predicted=LANDED_CREDITED                        tokens_in=173 tokens_out=92 latency_ms=0.218
[OK  ] credited_then_spent_spot_zero      expected=CREDITED_THEN_SPENT                    predicted=CREDITED_THEN_SPENT                    tokens_in=179 tokens_out=96 latency_ms=0.14
[OK  ] stuck_uncredited                   expected=STUCK_UNCREDITED                       predicted=STUCK_UNCREDITED                       tokens_in=166 tokens_out=88 latency_ms=0.122
[OK  ] held_not_landed                    expected=HELD_NOT_LANDED                        predicted=HELD_NOT_LANDED                        tokens_in=165 tokens_out=88 latency_ms=0.107
[OK  ] credited_partially_spent           expected=CREDITED_PARTIALLY_SPENT               predicted=CREDITED_PARTIALLY_SPENT               tokens_in=176 tokens_out=94 latency_ms=0.122
[OK  ] no_payout                          expected=NO_PAYOUT                              predicted=NO_PAYOUT                              tokens_in=157 tokens_out=84 latency_ms=0.099
[OK  ] amount_mismatch                    expected=AMOUNT_MISMATCH                        predicted=AMOUNT_MISMATCH                        tokens_in=165 tokens_out=88 latency_ms=0.117
[OK  ] landed_plus_separate_held          expected=LANDED_CREDITED_WITH_HELD_SEPARATE     predicted=LANDED_CREDITED_WITH_HELD_SEPARATE     tokens_in=179 tokens_out=98 latency_ms=0.147
----------------------------------------------------------------------------------------------------
correct=8/8 misclassified=0 accuracy=1.000
tokens_estimated: input=1360 output=728 total=2088 (ceil(len(text)/4) per text, minimum 1 (approximation))
simulated_cost_usd=0.00177200 (mock price table {'input': 0.5, 'output': 1.5} USD per 1M tokens; no paid model call was made)
total_latency_ms_measured=1.157
local_trace=traces/local-trace-fixed.json [simulated/local (NOT a Sentry trace)]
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
  `{role, parts}` JSON-string messages.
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

## Verified Sentry UI numbers (final rerun, fixed instrumentation)

Read from the Sentry UI on 2026-12-26 02:26-02:29 WIB (UTC+7).
Per-trace numbers only; these are the two final runs:

| mode | conversation id | trace id | root duration (UI) | root status | spans | issues/errors | correct | LLM calls | tool calls | Total Tokens (UI) | Total Cost (UI) | exact simulated cost (attributes) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buggy | `synthetic-buggy-26429387fe6a` | `198a5ec69536412585c4b7c771ca85d9` | 2.73 ms | ok | 41 | 0 / 0 | 3/8 | 16 | 24 | 2073 | <$0.01 | $0.00175650 |
| fixed | `synthetic-fixed-0b06e00aa287` | `b78e461e8a314577b998445417a4f5e1` | 2.90 ms | ok | 41 | 0 / 0 | 8/8 | 16 | 24 | 2088 | <$0.01 | $0.00177200 |

- Root both runs: `invoke_agent payout-reconciliation-agent`,
  op `gen_ai.invoke_agent`, status `ok`. Root name is identical for
  buggy/fixed; mode/correct are in the conversation id, root input,
  and attributes.
- Waterfall both runs: 16 `gen_ai.chat` + 24 `gen_ai.execute_tool`
  spans in the per-scenario pattern chat -> deposit tool -> ledger
  tool -> classify tool -> chat. Chat input/output readable, tool
  arguments/results readable (85-184 B payloads), full transcript
  with no `<not reported>`.
- Explore Agents: Agent Runs populated; All Agents dropdown active,
  listing `payout-reconciliation-agent`; Conversations contains both
  final runs (Messages 16, Cost <$0.01 each); LLM Calls filtered
  `has:gen_ai.output.messages` populated.
- UI Total Tokens 2073 / 2088 exactly match the local run totals
  above (sum of chat-span `gen_ai.usage.*` by construction).
- Cost: UI rounds to `<$0.01` per run; exact simulated values are
  in span attributes ($0.00175650 / $0.00177200, mock price table,
  never a bill). Provider icon renders unknown despite
  `gen_ai.provider.name=mock-local`. Root durations are local mock
  latency, not model-API latency.
- Dashboard aggregates at verification time were contaminated by
  the first instrumentation plus extra reruns (Agent Runs 6,
  Estimated Cost tooltip $0.0106, LLM 128, Tokens 14862, Tool 192).
  Those aggregates are NOT the two final runs and are not claimed
  as results anywhere; the dashboard screenshot is surface proof
  only, with the mixture stated in its caption.
- Screenshots (Sentry UI, cropped to remove account chrome/URL):
  `screenshots/buggy-waterfall.png`,
  `screenshots/fixed-waterfall.png`,
  `screenshots/buggy-agent-activity.png`,
  `screenshots/fixed-agent-activity.png`,
  `screenshots/ai-agents-overview.png`. Uncropped `-full.png`
  versions stay local and out of the public repo.

#!/usr/bin/env python3
"""Synthetic deposit-vs-Spot payout reconciliation agent.

Purpose
-------
A bounty agent gets paid, then has to answer one deceptively simple
question: did the money actually land? Three different surfaces can
disagree:

1. an on-chain deposit balance (money arrived at a deposit address),
2. a Spot balance (money currently sitting in the exchange account), and
3. a Spot ledger (money was credited, and may since have been spent).

This demo reconciles those three synthetic surfaces and classifies each
payout. It ships two classifiers:

- ``buggy`` (v1): the original logic. It treats ``held`` as received money
  and reads ``spot_balance == 0`` as "stuck", ignoring the ledger. It
  therefore calls a credited-then-spent payout "stuck uncredited" and a
  held-only payout "stuck" instead of "held, not landed".
- ``fixed`` (v2): reads the ledger before concluding anything, and never
  counts held money as landed.

What is real vs simulated
-------------------------
- REAL: this code, the classification logic, the tests, the measured
  wall-clock latency, and (only when ``SENTRY_DSN`` is set and
  ``sentry-sdk`` is installed) the Sentry transaction/spans sent to Sentry.
- SIMULATED / MOCK: every fixture amount, the "model" step (a deterministic
  local template function -- no model API is called, nothing is paid for),
  the token counts (a transparent character-based approximation, see
  ``approx_tokens``), and the dollar cost (computed from the stated mock
  price table below). Without a DSN, the trace written to ``traces/`` is a
  local JSON file and is labelled ``simulated/local`` everywhere it appears.
  It is not a Sentry trace and must not be presented as one.

No real wallet addresses, transaction hashes, emails, names, or secrets
appear anywhere in this project. The only credential it can use is a
Sentry DSN supplied through the ``SENTRY_DSN`` environment variable.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from fixtures import SCENARIOS, SCENARIOS_BY_ID

# --------------------------------------------------------------------------
# Mock price table (SIMULATED). These are invented round numbers used only
# to demonstrate cost arithmetic on approximated token counts. They are not
# any provider's real prices, and no paid model call is ever made.
# --------------------------------------------------------------------------
MOCK_PRICE_TABLE_USD_PER_1M_TOKENS = {
    "input": 0.50,
    "output": 1.50,
}

EPSILON = 1e-9

AGENT_NAME = "payout-reconciliation-agent"
MODEL_NAME = "mock-local-template"
# Honest provider label: this is a local deterministic template, not a
# hosted model provider. Sentry's manual-instrumentation convention asks
# for gen_ai.provider.name on chat spans; "mock-local" says exactly that.
PROVIDER_NAME = "mock-local"


def messages_json(role: str, content: str) -> str:
    """Sentry/OTel GenAI message format: JSON string of {role, parts}."""
    return json.dumps(
        [{"role": role, "parts": [{"type": "text", "content": content}]}]
    )


def simulated_cost_breakdown(input_tokens: int, output_tokens: int) -> dict:
    """Per-chat-span simulated cost from the mock price table.

    Sent as Sentry custom-cost attributes (gen_ai.cost.*) so the Agents
    dashboard can read a cost for the unknown mock model. It remains
    simulated arithmetic on invented prices -- never a bill.
    """
    input_cost = (
        input_tokens * MOCK_PRICE_TABLE_USD_PER_1M_TOKENS["input"] / 1_000_000
    )
    output_cost = (
        output_tokens * MOCK_PRICE_TABLE_USD_PER_1M_TOKENS["output"] / 1_000_000
    )
    return {
        "gen_ai.cost.input_tokens": round(input_cost, 10),
        "gen_ai.cost.output_tokens": round(output_cost, 10),
        "gen_ai.cost.total_tokens": round(input_cost + output_cost, 10),
        "cost.simulated": True,
        "cost.mock_price_table": "input $0.50 / output $1.50 per 1M tokens (invented)",
    }


def approx_tokens(text: str) -> int:
    """Transparent tokenizer approximation: ceil(len(text) / 4), minimum 1.

    This is the well-known rough "about four characters per token" rule of
    thumb. It is deterministic and auditable, but it is NOT a real
    tokenizer and its counts are labelled estimated/simulated in output.
    """
    return max(1, math.ceil(len(text) / 4))


def simulated_cost_usd(input_tokens: int, output_tokens: int) -> float:
    """Cost from the stated mock price table. Simulated, never billed."""
    return (
        input_tokens * MOCK_PRICE_TABLE_USD_PER_1M_TOKENS["input"]
        + output_tokens * MOCK_PRICE_TABLE_USD_PER_1M_TOKENS["output"]
    ) / 1_000_000


# --------------------------------------------------------------------------
# Deterministic local "model" step (MOCK -- honestly labelled).
# No network, no API key, no paid call. Same input -> same output.
# --------------------------------------------------------------------------
def mock_model_step(stage: str, scenario_id: str, context: str) -> str:
    """Return a canned, deterministic plan/summary string.

    This stands in for an LLM call so the tracing shape (model span -> tool
    spans -> model span) matches a real agent loop, without pretending a
    real model ran.
    """
    if stage == "plan":
        return (
            f"[mock-model] Plan for {scenario_id}: fetch the synthetic "
            "on-chain deposit balance, fetch the synthetic Spot ledger, "
            "then classify the payout from all three surfaces."
        )
    if stage == "summarize":
        return (
            f"[mock-model] Summary for {scenario_id}: classification is "
            f"based on deposit, Spot balance, ledger credit/spend, and held "
            f"amounts. Context considered: {context}"
        )
    raise ValueError(f"unknown mock model stage: {stage!r}")


# --------------------------------------------------------------------------
# Tool calls. In a production agent these would query a chain explorer and
# an exchange API. Here they read synthetic fixtures only.
# --------------------------------------------------------------------------
def fetch_onchain_deposit_balance(scenario_id: str) -> dict:
    """Tool: synthetic on-chain deposit balance for one scenario."""
    scenario = SCENARIOS_BY_ID[scenario_id]
    return {
        "tool": "fetch_onchain_deposit_balance",
        "scenario_id": scenario_id,
        "onchain_deposit": scenario["onchain_deposit"],
        "held": scenario["held"],
        "source": "synthetic fixture (simulated)",
    }


def fetch_spot_ledger(scenario_id: str) -> dict:
    """Tool: synthetic Spot balance + ledger credit/spend for one scenario."""
    scenario = SCENARIOS_BY_ID[scenario_id]
    return {
        "tool": "fetch_spot_ledger",
        "scenario_id": scenario_id,
        "spot_balance": scenario["spot_balance"],
        "ledger_credit": scenario["ledger_credit"],
        "ledger_spend": scenario["ledger_spend"],
        "source": "synthetic fixture (simulated)",
    }


def classify_payout(deposit: dict, ledger: dict, mode: str) -> str:
    """Tool: classify one payout from the two tool results.

    ``mode="buggy"`` is v1, kept deliberately so the failure is
    reproducible. ``mode="fixed"`` is v2.
    """
    onchain = deposit["onchain_deposit"]
    held = deposit["held"]
    spot = ledger["spot_balance"]
    credit = ledger["ledger_credit"]
    spend = ledger["ledger_spend"]

    if mode == "buggy":
        # --- v1 (buggy) -------------------------------------------------
        # Bug 1: held money is added to received money, so a payout that
        #        has not landed at all looks like it arrived.
        # Bug 2: spot == 0 is read as "stuck" without ever checking the
        #        ledger, so credited-then-spent (Spot legitimately back
        #        at 0) is misreported as stuck-uncredited.
        # Bug 3: any positive Spot balance is "landed", so amount
        #        mismatches and partial spends are silently waved through.
        total_received = onchain + held
        if total_received > EPSILON and spot <= EPSILON:
            return "STUCK_UNCREDITED"
        if total_received > EPSILON and spot > EPSILON:
            return "LANDED_CREDITED"
        return "NO_PAYOUT"

    if mode == "fixed":
        # --- v2 (fixed) -------------------------------------------------
        # Held is never counted as landed, and the ledger is checked
        # before Spot == 0 is allowed to mean "stuck".
        if onchain <= EPSILON and credit <= EPSILON:
            return "HELD_NOT_LANDED" if held > EPSILON else "NO_PAYOUT"
        if onchain > EPSILON and credit <= EPSILON:
            return "STUCK_UNCREDITED"
        if abs(credit - onchain) > EPSILON:
            return "AMOUNT_MISMATCH"
        if spend >= credit - EPSILON and spot <= EPSILON:
            return "CREDITED_THEN_SPENT"
        if spend > EPSILON:
            return "CREDITED_PARTIALLY_SPENT"
        if held > EPSILON:
            return "LANDED_CREDITED_WITH_HELD_SEPARATE"
        return "LANDED_CREDITED"

    raise ValueError(f"unknown mode: {mode!r} (expected 'buggy' or 'fixed')")


# --------------------------------------------------------------------------
# Tracing: real Sentry when SENTRY_DSN is set AND sentry-sdk is installed;
# otherwise a local JSON trace explicitly labelled simulated/local.
# --------------------------------------------------------------------------
class Tracer:
    """Records spans locally, and mirrors them to Sentry when configured.

    ``trace_mode`` is one of:
    - ``"sentry"``: DSN present and SDK importable; a real transaction and
      spans are sent to Sentry.
    - ``"local-simulated"``: no DSN; only the local JSON fallback exists.
    - ``"local-simulated (SENTRY_DSN set but sentry-sdk not installed)"``:
      DSN present but SDK missing; nothing was sent, and the output says so
      instead of pretending otherwise.
    """

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.local_spans: list[dict] = []
        self._sentry_sdk = None
        self._transaction = None
        # Synthetic, opaque, per-run conversation id (mode-scoped). No
        # user/session identifier from any real system is used.
        self.conversation_id = f"synthetic-{mode}-{uuid.uuid4().hex[:12]}"
        self.root_record: dict = {}

        dsn = os.environ.get("SENTRY_DSN", "").strip()
        if not dsn:
            self.trace_mode = "local-simulated"
            return
        try:
            import sentry_sdk  # optional dependency, see requirements.txt
        except ImportError:
            self.trace_mode = (
                "local-simulated (SENTRY_DSN set but sentry-sdk not installed)"
            )
            print(
                "WARNING: SENTRY_DSN is set but sentry-sdk is not installed; "
                "nothing will be sent to Sentry. Install requirements.txt "
                "for a real Sentry run.",
                file=sys.stderr,
            )
            return

        sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0)
        self._sentry_sdk = sentry_sdk
        self.trace_mode = "sentry"
        # Official Python helper when available (SDK 2.x:
        # sentry_sdk.ai.set_conversation_id). We also set
        # gen_ai.conversation.id explicitly on every span, per the
        # current manual-instrumentation docs, so grouping does not
        # depend on scope-copy behaviour alone.
        try:
            from sentry_sdk.ai import set_conversation_id

            set_conversation_id(self.conversation_id)
        except Exception:
            pass

    @contextmanager
    def transaction(self, name: str | None = None):
        """Open the root invoke_agent span/transaction and time the run.

        Sentry Agent Tracing convention (manual instrumentation docs):
        op ``gen_ai.invoke_agent``, name ``invoke_agent {agent name}``,
        ``gen_ai.operation.name=invoke_agent`` and
        ``gen_ai.agent.name`` set at span start. The previous
        ``agent.run`` root was readable as a trace but did not count as
        an Agent Run in the Agents dashboard.
        """
        started = time.perf_counter()
        root_name = f"invoke_agent {AGENT_NAME}"
        root_attributes = {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT_NAME,
            "gen_ai.conversation.id": self.conversation_id,
            "gen_ai.input.messages": messages_json(
                "user",
                f"Reconcile the synthetic payout scenarios in {self.mode} "
                "mode and classify whether each payout landed. "
                "All data is synthetic; the model step is a local mock.",
            ),
            "agent.mode": self.mode,
            "data.synthetic": True,
            "model.mock": True,
        }
        self.root_record = {
            "op": "gen_ai.invoke_agent",
            "name": root_name,
            "attributes": dict(root_attributes),
            "status": "ok",
        }
        if self._sentry_sdk is not None:
            self._transaction = self._sentry_sdk.start_transaction(
                op="gen_ai.invoke_agent", name=root_name
            )
            for key, value in root_attributes.items():
                self._transaction.set_data(key, value)
            self._transaction.set_tag("agent.mode", self.mode)
            self._transaction.set_tag("data.synthetic", "true")
            self._transaction.set_tag("model.mock", "true")
            self._transaction.set_tag("gen_ai.agent.name", AGENT_NAME)
        try:
            yield self
        except Exception:
            self.root_record["status"] = "internal_error"
            if self._transaction is not None:
                self._transaction.set_status("internal_error")
            raise
        finally:
            self.total_duration_ms = (time.perf_counter() - started) * 1000
            if self._transaction is not None:
                if self.root_record.get("status") == "ok":
                    self._transaction.set_status("ok")
                # Root attributes may have gained output/totals during
                # the run; mirror the final set before finishing.
                for key, value in self.root_record["attributes"].items():
                    self._transaction.set_data(key, value)
                self._transaction.finish()
                self._sentry_sdk.flush(timeout=5)

    @contextmanager
    def span(self, op: str, name: str, **attributes):
        """One child span: a model step, a tool call, or classification."""
        started = time.perf_counter()
        sentry_span = None
        if self._transaction is not None:
            sentry_span = self._transaction.start_child(op=op, name=name)
            for key, value in attributes.items():
                sentry_span.set_data(key, value)
        record = {
            "op": op,
            "name": name,
            "attributes": attributes,
            "status": "ok",
        }
        try:
            yield record
        except Exception:
            record["status"] = "internal_error"
            if sentry_span is not None:
                sentry_span.set_status("internal_error")
            raise
        finally:
            record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
            self.local_spans.append(record)
            if sentry_span is not None:
                for key, value in record["attributes"].items():
                    sentry_span.set_data(key, value)
                if record.get("status") == "ok":
                    sentry_span.set_status("ok")
                sentry_span.finish()

    def set_transaction_measurements(self, summary: dict) -> None:
        """Attach run totals to the root invoke_agent span.

        Token totals here are, by construction, the exact sum of the
        gen_ai.usage.* values on the child chat spans (see
        run_scenario). They are stored as agent.*_estimated data --
        deliberately NOT as gen_ai.usage.* on the root, so dashboard
        token sums over chat spans are not double-counted. Likewise
        the simulated cost total stays a root data field; the
        gen_ai.cost.* custom-cost attributes live only on chat spans,
        where Sentry's cost docs say to send them, so
        sum(gen_ai.cost.total_tokens) equals the simulated total.
        """
        totals = {
            "agent.input_tokens_estimated": summary["input_tokens_estimated"],
            "agent.output_tokens_estimated": summary["output_tokens_estimated"],
            "agent.total_tokens_estimated": summary["total_tokens_estimated"],
            "agent.simulated_cost_usd": summary["simulated_cost_usd"],
            "cost.simulated": True,
            "agent.correct": f"{summary['correct']}/{summary['scenarios']}",
            "gen_ai.output.messages": messages_json(
                "assistant",
                f"[mock-model] Reconciled {summary['scenarios']} synthetic "
                f"scenarios in {summary['mode']} mode: "
                f"{summary['correct']}/{summary['scenarios']} correct, "
                f"{summary['misclassified']} misclassified. "
                "Tokens estimated, cost simulated.",
            ),
        }
        self.root_record.setdefault("attributes", {}).update(totals)
        if self._transaction is None:
            return
        for key, value in totals.items():
            self._transaction.set_data(key, value)
        self._transaction.set_tag(
            "agent.correct", f"{summary['correct']}/{summary['scenarios']}"
        )

    def write_local_trace(self, path: Path, summary: dict, results: list) -> Path:
        """Write the local JSON fallback trace, labelled simulated/local."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "trace_kind": "simulated/local",
            "disclosure": (
                "Local JSON fallback written because no live Sentry "
                "transaction was sent for this run. This is NOT a Sentry "
                "trace. Fixtures, model step, token counts, and cost are "
                "simulated; latency and classification are real local "
                "measurements."
            ),
            "trace_mode": self.trace_mode,
            "mode": self.mode,
            "summary": summary,
            "results": results,
            "root": self.root_record,
            "spans": self.local_spans,
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path


# --------------------------------------------------------------------------
# Agent loop: mock model plan -> tool calls -> classify -> mock summary.
# --------------------------------------------------------------------------
def _chat_attributes(tracer: Tracer, scenario_id: str, input_text: str) -> dict:
    """Attributes set at chat-span start, per Sentry manual docs."""
    return {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": PROVIDER_NAME,
        "gen_ai.request.model": MODEL_NAME,
        "gen_ai.response.model": MODEL_NAME,
        "gen_ai.agent.name": AGENT_NAME,
        "gen_ai.conversation.id": tracer.conversation_id,
        "gen_ai.input.messages": messages_json("user", input_text),
        "gen_ai.usage.input_tokens": approx_tokens(input_text),
        "model.mock": True,
        "data.synthetic": True,
        "scenario_id": scenario_id,
        "scenario.id": scenario_id,
    }


def _finish_chat(rec: dict, input_text: str, output_text: str) -> tuple[int, int]:
    """Fill output/usage/cost on a chat span; return (input, output) tokens.

    The returned counts are exactly the gen_ai.usage.* values on the
    span, so run totals built from them reconcile with what Sentry
    sums over chat spans.
    """
    input_tokens = approx_tokens(input_text)
    output_tokens = approx_tokens(output_text)
    rec["attributes"].update(
        {
            "gen_ai.output.messages": messages_json("assistant", output_text),
            "gen_ai.response.finish_reasons": json.dumps(["stop"]),
            "gen_ai.usage.input_tokens": input_tokens,
            "gen_ai.usage.output_tokens": output_tokens,
            "gen_ai.usage.total_tokens": input_tokens + output_tokens,
            **simulated_cost_breakdown(input_tokens, output_tokens),
        }
    )
    return input_tokens, output_tokens


def _tool_attributes(tracer: Tracer, scenario_id: str, tool_name: str) -> dict:
    return {
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": AGENT_NAME,
        "gen_ai.conversation.id": tracer.conversation_id,
        "gen_ai.tool.name": tool_name,
        "gen_ai.tool.call.arguments": json.dumps({"scenario_id": scenario_id}),
        "data.synthetic": True,
        "scenario_id": scenario_id,
        "scenario.id": scenario_id,
    }


def run_scenario(scenario: dict, mode: str, tracer: Tracer) -> dict:
    scenario_id = scenario["id"]
    started = time.perf_counter()

    prompt = (
        f"Reconcile synthetic payout scenario {scenario_id}. Decide whether "
        "the payout landed, is held, is stuck uncredited, was credited and "
        "spent, or mismatches, using the deposit balance and Spot ledger."
    )

    with tracer.span(
        "gen_ai.chat",
        f"chat {MODEL_NAME}",
        **_chat_attributes(tracer, scenario_id, prompt),
    ) as rec:
        plan = mock_model_step("plan", scenario_id, prompt)
        plan_in, plan_out = _finish_chat(rec, prompt, plan)

    with tracer.span(
        "gen_ai.execute_tool",
        "execute_tool fetch_onchain_deposit_balance",
        **_tool_attributes(
            tracer, scenario_id, "fetch_onchain_deposit_balance"
        ),
    ) as rec:
        deposit = fetch_onchain_deposit_balance(scenario_id)
        rec["attributes"]["gen_ai.tool.call.result"] = json.dumps(
            deposit, sort_keys=True
        )

    with tracer.span(
        "gen_ai.execute_tool",
        "execute_tool fetch_spot_ledger",
        **_tool_attributes(tracer, scenario_id, "fetch_spot_ledger"),
    ) as rec:
        ledger = fetch_spot_ledger(scenario_id)
        rec["attributes"]["gen_ai.tool.call.result"] = json.dumps(
            ledger, sort_keys=True
        )

    classify_attrs = _tool_attributes(tracer, scenario_id, "classify_payout")
    classify_attrs["classifier.mode"] = mode
    classify_attrs["gen_ai.tool.call.arguments"] = json.dumps(
        {"deposit": deposit, "ledger": ledger, "mode": mode}, sort_keys=True
    )
    with tracer.span(
        "gen_ai.execute_tool",
        "execute_tool classify_payout",
        **classify_attrs,
    ) as rec:
        predicted = classify_payout(deposit, ledger, mode)
        rec["attributes"]["classification"] = predicted
        rec["attributes"]["expected"] = scenario["expected"]
        rec["attributes"]["correct"] = predicted == scenario["expected"]
        rec["attributes"]["gen_ai.tool.call.result"] = json.dumps(
            {
                "classification": predicted,
                "expected": scenario["expected"],
                "correct": predicted == scenario["expected"],
            },
            sort_keys=True,
        )

    # The summarize chat call really does ingest the synthetic tool
    # results, so its input text -- and therefore its estimated input
    # tokens -- includes them. This is the reconciliation fix: the
    # previous version counted tool-result text in the run total but
    # not in any chat span, so the root estimate (1801/1809) could
    # never match Sentry's sum over chat spans (1189/1205 in the UI).
    # Now run input/output totals are exactly the sum of the two chat
    # spans' gen_ai.usage.* values, by construction.
    summary_input = (
        f"Summarize synthetic payout scenario {scenario_id}. "
        f"Deposit tool result: {json.dumps(deposit, sort_keys=True)} "
        f"Spot ledger tool result: {json.dumps(ledger, sort_keys=True)} "
        f"Classification: {predicted}."
    )
    with tracer.span(
        "gen_ai.chat",
        f"chat {MODEL_NAME}",
        **_chat_attributes(tracer, scenario_id, summary_input),
    ) as rec:
        summary_text = mock_model_step(
            "summarize", scenario_id, f"classification={predicted}"
        )
        summary_in, summary_out = _finish_chat(
            rec, summary_input, summary_text
        )

    input_tokens = plan_in + summary_in
    output_tokens = plan_out + summary_out
    latency_ms = (time.perf_counter() - started) * 1000

    return {
        "scenario_id": scenario_id,
        "expected": scenario["expected"],
        "predicted": predicted,
        "correct": predicted == scenario["expected"],
        "input_tokens_estimated": input_tokens,
        "output_tokens_estimated": output_tokens,
        "total_tokens_estimated": input_tokens + output_tokens,
        "chat_usage_tokens": {
            "input": input_tokens,
            "output": output_tokens,
            "total": input_tokens + output_tokens,
            "note": (
                "Exact sum of gen_ai.usage.* on this scenario's two "
                "chat spans; run totals reconcile with Sentry's sum "
                "over chat spans by construction."
            ),
        },
        "simulated_cost_usd": simulated_cost_usd(input_tokens, output_tokens),
        "latency_ms_measured": round(latency_ms, 3),
    }

def run(mode: str, scenario: str, trace_out: Path | None) -> dict:
    if scenario == "all":
        selected = SCENARIOS
    elif scenario in SCENARIOS_BY_ID:
        selected = [SCENARIOS_BY_ID[scenario]]
    else:
        known = ", ".join(["all"] + [s["id"] for s in SCENARIOS])
        raise SystemExit(f"unknown scenario {scenario!r}; choose one of: {known}")

    tracer = Tracer(mode)
    with tracer.transaction():
        results = [run_scenario(s, mode, tracer) for s in selected]
        summary = {
            "mode": mode,
            "trace_mode": tracer.trace_mode,
            "scenarios": len(results),
            "correct": sum(1 for r in results if r["correct"]),
            "misclassified": sum(1 for r in results if not r["correct"]),
            "input_tokens_estimated": sum(
                r["input_tokens_estimated"] for r in results
            ),
            "output_tokens_estimated": sum(
                r["output_tokens_estimated"] for r in results
            ),
            "simulated_cost_usd": round(
                sum(r["simulated_cost_usd"] for r in results), 8
            ),
            "agent_name": AGENT_NAME,
            "conversation_id": tracer.conversation_id,
            "chat_calls": 2 * len(results),
            "tool_calls": 3 * len(results),
            "token_reconciliation": (
                "input/output/total estimated tokens are the exact sum "
                "of gen_ai.usage.* across the run's chat spans"
            ),
            "mock_price_table_usd_per_1m_tokens": MOCK_PRICE_TABLE_USD_PER_1M_TOKENS,
            "token_estimator": "ceil(len(text)/4) per text, minimum 1 (approximation)",
        }
        summary["total_tokens_estimated"] = (
            summary["input_tokens_estimated"] + summary["output_tokens_estimated"]
        )
        summary["accuracy"] = (
            summary["correct"] / summary["scenarios"] if summary["scenarios"] else 0
        )
        tracer.set_transaction_measurements(summary)

    summary["total_latency_ms_measured"] = round(tracer.total_duration_ms, 3)

    # Local fallback trace whenever no real Sentry transaction was sent.
    if tracer.trace_mode != "sentry":
        out = trace_out or Path("traces") / f"local-trace-{mode}.json"
        written = tracer.write_local_trace(out, summary, results)
        summary["local_trace_path"] = str(written)
        summary["local_trace_kind"] = "simulated/local (NOT a Sentry trace)"
    else:
        summary["local_trace_path"] = None
        summary["sentry_note"] = (
            "Real Sentry transaction sent via sentry-sdk; verify it in the "
            "Sentry UI before quoting any trace numbers."
        )

    return {"summary": summary, "results": results}


def print_human(report: dict) -> None:
    summary = report["summary"]
    print(f"mode={summary['mode']}  trace_mode={summary['trace_mode']}")
    print(
        f"agent={summary.get('agent_name')}  "
        f"conversation_id={summary.get('conversation_id')}  "
        f"chat_calls={summary.get('chat_calls')}  "
        f"tool_calls={summary.get('tool_calls')}"
    )
    print(
        "fixtures/model/tokens/cost: SIMULATED  |  "
        "classification/latency: measured locally"
    )
    print("-" * 100)
    for r in report["results"]:
        mark = "OK  " if r["correct"] else "MISS"
        print(
            f"[{mark}] {r['scenario_id']:<34} expected={r['expected']:<38} "
            f"predicted={r['predicted']:<38} "
            f"tokens_in={r['input_tokens_estimated']} "
            f"tokens_out={r['output_tokens_estimated']} "
            f"latency_ms={r['latency_ms_measured']}"
        )
    print("-" * 100)
    print(
        f"correct={summary['correct']}/{summary['scenarios']} "
        f"misclassified={summary['misclassified']} "
        f"accuracy={summary['accuracy']:.3f}"
    )
    print(
        f"tokens_estimated: input={summary['input_tokens_estimated']} "
        f"output={summary['output_tokens_estimated']} "
        f"total={summary['total_tokens_estimated']} "
        f"({summary['token_estimator']})"
    )
    print(
        f"simulated_cost_usd={summary['simulated_cost_usd']:.8f} "
        f"(mock price table {summary['mock_price_table_usd_per_1m_tokens']} "
        "USD per 1M tokens; no paid model call was made)"
    )
    print(f"total_latency_ms_measured={summary['total_latency_ms_measured']}")
    if summary.get("local_trace_path"):
        print(
            f"local_trace={summary['local_trace_path']} "
            f"[{summary['local_trace_kind']}]"
        )
    if summary.get("sentry_note"):
        print(summary["sentry_note"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Synthetic deposit-vs-Spot payout reconciliation agent "
            "(mock model, synthetic fixtures; real Sentry tracing only "
            "when SENTRY_DSN is set and sentry-sdk is installed)."
        )
    )
    parser.add_argument("--mode", choices=["buggy", "fixed"], required=True,
                        help="buggy = v1 logic with the real bug; fixed = v2")
    parser.add_argument("--scenario", default="all",
                        help="'all' or one scenario id from fixtures.py")
    parser.add_argument("--trace-out", type=Path, default=None,
                        help="path for the local simulated trace JSON "
                             "(default: traces/local-trace-<mode>.json)")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON instead of text")
    args = parser.parse_args(argv)

    report = run(args.mode, args.scenario, args.trace_out)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

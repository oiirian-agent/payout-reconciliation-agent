"""Tests proving the v1 bug is real and v2 fixes it.

Run with either:
    python3 -m unittest discover -s tests -v
    python3 -m pytest tests -q        (if pytest is installed)

All fixtures are synthetic; no network, DSN, or paid model call is used.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Make sure a stray DSN in the environment can never turn a test run into
# a real Sentry send.
os.environ.pop("SENTRY_DSN", None)

from agent import (  # noqa: E402
    AGENT_NAME,
    approx_tokens,
    classify_payout,
    fetch_onchain_deposit_balance,
    fetch_spot_ledger,
    run,
    simulated_cost_usd,
)
from fixtures import SCENARIOS, SCENARIOS_BY_ID  # noqa: E402


def classify(scenario_id: str, mode: str) -> str:
    return classify_payout(
        fetch_onchain_deposit_balance(scenario_id),
        fetch_spot_ledger(scenario_id),
        mode,
    )


class TestBuggyV1Misclassifies(unittest.TestCase):
    def test_credited_then_spent_called_stuck(self):
        # Headline bug: Spot is 0 because the credit was spent, yet v1
        # reports it as stuck-uncredited.
        self.assertEqual(
            classify("credited_then_spent_spot_zero", "buggy"),
            "STUCK_UNCREDITED",
        )
        self.assertNotEqual(
            classify("credited_then_spent_spot_zero", "buggy"),
            SCENARIOS_BY_ID["credited_then_spent_spot_zero"]["expected"],
        )

    def test_held_only_called_stuck(self):
        # Held money counted as received -> "stuck" instead of held.
        self.assertEqual(classify("held_not_landed", "buggy"), "STUCK_UNCREDITED")

    def test_amount_mismatch_waved_through(self):
        self.assertEqual(classify("amount_mismatch", "buggy"), "LANDED_CREDITED")

    def test_partial_spend_waved_through(self):
        self.assertEqual(
            classify("credited_partially_spent", "buggy"), "LANDED_CREDITED"
        )

    def test_landed_plus_held_double_counted_as_plain_landed(self):
        self.assertEqual(
            classify("landed_plus_separate_held", "buggy"), "LANDED_CREDITED"
        )

    def test_buggy_accuracy_is_three_of_eight(self):
        correct = sum(
            1 for s in SCENARIOS if classify(s["id"], "buggy") == s["expected"]
        )
        self.assertEqual(correct, 3)
        self.assertEqual(len(SCENARIOS), 8)


class TestFixedV2ClassifiesCorrectly(unittest.TestCase):
    def test_every_scenario_matches_expected(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario["id"]):
                self.assertEqual(
                    classify(scenario["id"], "fixed"), scenario["expected"]
                )

    def test_credited_then_spent_is_not_stuck(self):
        self.assertEqual(
            classify("credited_then_spent_spot_zero", "fixed"),
            "CREDITED_THEN_SPENT",
        )

    def test_genuinely_stuck_is_still_stuck(self):
        # The fix must not just relabel everything: deposit present, no
        # ledger credit at all, is still stuck-uncredited.
        self.assertEqual(classify("stuck_uncredited", "fixed"), "STUCK_UNCREDITED")

    def test_held_is_never_landed(self):
        self.assertEqual(classify("held_not_landed", "fixed"), "HELD_NOT_LANDED")
        self.assertEqual(
            classify("landed_plus_separate_held", "fixed"),
            "LANDED_CREDITED_WITH_HELD_SEPARATE",
        )


class TestAccountingAndRun(unittest.TestCase):
    def test_token_estimator_is_the_stated_approximation(self):
        self.assertEqual(approx_tokens(""), 1)          # minimum 1
        self.assertEqual(approx_tokens("abcd"), 1)      # ceil(4/4)
        self.assertEqual(approx_tokens("abcde"), 2)     # ceil(5/4)
        self.assertEqual(approx_tokens("a" * 40), 10)   # ceil(40/4)

    def test_simulated_cost_uses_mock_price_table(self):
        # 1M input @ $0.50 + 1M output @ $1.50 = $2.00 simulated.
        self.assertAlmostEqual(simulated_cost_usd(1_000_000, 1_000_000), 2.0)
        self.assertEqual(simulated_cost_usd(0, 0), 0.0)

    def test_run_without_dsn_uses_labelled_local_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            report = run("fixed", "all", trace_path)
            summary = report["summary"]
            self.assertEqual(summary["trace_mode"], "local-simulated")
            self.assertIn("simulated/local", summary["local_trace_kind"])
            self.assertEqual(summary["correct"], 8)
            self.assertEqual(summary["misclassified"], 0)
            self.assertTrue(trace_path.exists())
            self.assertIn(
                '"trace_kind": "simulated/local"',
                trace_path.read_text(encoding="utf-8"),
            )

    def test_run_buggy_reports_misclassifications(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run("buggy", "all", Path(tmp) / "trace.json")
            self.assertEqual(report["summary"]["correct"], 3)
            self.assertEqual(report["summary"]["misclassified"], 5)

    def test_single_scenario_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run(
                "fixed", "credited_then_spent_spot_zero", Path(tmp) / "t.json"
            )
            self.assertEqual(report["summary"]["scenarios"], 1)
            self.assertEqual(
                report["results"][0]["predicted"], "CREDITED_THEN_SPENT"
            )

    def test_token_totals_are_positive_and_consistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = run("fixed", "all", Path(tmp) / "t.json")["summary"]
            self.assertGreater(summary["input_tokens_estimated"], 0)
            self.assertGreater(summary["output_tokens_estimated"], 0)
            self.assertEqual(
                summary["total_tokens_estimated"],
                summary["input_tokens_estimated"]
                + summary["output_tokens_estimated"],
            )
            self.assertGreater(summary["simulated_cost_usd"], 0)
            self.assertGreaterEqual(summary["total_latency_ms_measured"], 0)


class TestInstrumentationAttributes(unittest.TestCase):
    """Span shape must match Sentry manual Agent Tracing conventions."""

    def _payload(self, mode="fixed"):
        with tempfile.TemporaryDirectory() as tmp:
            trace_path = Path(tmp) / "trace.json"
            report = run(mode, "all", trace_path)
            return report, json.loads(trace_path.read_text(encoding="utf-8"))

    def test_root_is_invoke_agent_with_agent_and_conversation(self):
        report, payload = self._payload()
        root = payload["root"]
        self.assertEqual(root["op"], "gen_ai.invoke_agent")
        self.assertEqual(root["name"], f"invoke_agent {AGENT_NAME}")
        self.assertEqual(root["status"], "ok")
        attrs = root["attributes"]
        self.assertEqual(attrs["gen_ai.operation.name"], "invoke_agent")
        self.assertEqual(attrs["gen_ai.agent.name"], AGENT_NAME)
        self.assertTrue(attrs["gen_ai.conversation.id"].startswith("synthetic-fixed-"))
        self.assertEqual(attrs["gen_ai.conversation.id"], report["summary"]["conversation_id"])
        for key in ("gen_ai.input.messages", "gen_ai.output.messages"):
            messages = json.loads(attrs[key])
            self.assertEqual(messages[0]["parts"][0]["type"], "text")
            self.assertIn("content", messages[0]["parts"][0])

    def test_every_span_carries_agent_conversation_and_ok_status(self):
        _, payload = self._payload()
        self.assertEqual(len(payload["spans"]), 40)
        for span in payload["spans"]:
            self.assertEqual(span["status"], "ok")
            self.assertEqual(span["attributes"]["gen_ai.agent.name"], AGENT_NAME)
            self.assertEqual(
                span["attributes"]["gen_ai.conversation.id"],
                payload["root"]["attributes"]["gen_ai.conversation.id"],
            )

    def test_chat_spans_have_messages_usage_and_simulated_cost(self):
        report, payload = self._payload()
        chats = [s for s in payload["spans"] if s["op"] == "gen_ai.chat"]
        tools = [s for s in payload["spans"] if s["op"] == "gen_ai.execute_tool"]
        self.assertEqual(len(chats), 16)
        self.assertEqual(len(tools), 24)
        for span in chats:
            attrs = span["attributes"]
            self.assertEqual(attrs["gen_ai.operation.name"], "chat")
            self.assertEqual(attrs["gen_ai.provider.name"], "mock-local")
            self.assertEqual(attrs["gen_ai.request.model"], "mock-local-template")
            self.assertTrue(attrs["model.mock"])
            self.assertTrue(attrs["cost.simulated"])
            in_msgs = json.loads(attrs["gen_ai.input.messages"])
            out_msgs = json.loads(attrs["gen_ai.output.messages"])
            self.assertEqual(in_msgs[0]["role"], "user")
            self.assertEqual(out_msgs[0]["role"], "assistant")
            self.assertEqual(in_msgs[0]["parts"][0]["type"], "text")
            self.assertEqual(
                attrs["gen_ai.usage.total_tokens"],
                attrs["gen_ai.usage.input_tokens"] + attrs["gen_ai.usage.output_tokens"],
            )
            self.assertAlmostEqual(
                attrs["gen_ai.cost.total_tokens"],
                attrs["gen_ai.cost.input_tokens"] + attrs["gen_ai.cost.output_tokens"],
                places=10,
            )
        for span in tools:
            self.assertNotIn("gen_ai.cost.total_tokens", span["attributes"])
            self.assertIn("gen_ai.tool.name", span["attributes"])
        self.assertAlmostEqual(
            sum(s["attributes"]["gen_ai.cost.total_tokens"] for s in chats),
            report["summary"]["simulated_cost_usd"],
            places=8,
        )

    def test_run_tokens_equal_sum_of_chat_usage_both_modes(self):
        for mode, correct in (("buggy", 3), ("fixed", 8)):
            with self.subTest(mode=mode):
                report, payload = self._payload(mode)
                summary = report["summary"]
                chats = [s for s in payload["spans"] if s["op"] == "gen_ai.chat"]
                self.assertEqual(summary["correct"], correct)
                self.assertEqual(
                    summary["input_tokens_estimated"],
                    sum(s["attributes"]["gen_ai.usage.input_tokens"] for s in chats),
                )
                self.assertEqual(
                    summary["output_tokens_estimated"],
                    sum(s["attributes"]["gen_ai.usage.output_tokens"] for s in chats),
                )
                self.assertEqual(
                    summary["total_tokens_estimated"],
                    sum(s["attributes"]["gen_ai.usage.total_tokens"] for s in chats),
                )
                root_attrs = payload["root"]["attributes"]
                self.assertEqual(root_attrs["agent.total_tokens_estimated"], summary["total_tokens_estimated"])
                self.assertNotIn("gen_ai.usage.total_tokens", root_attrs)


if __name__ == "__main__":
    unittest.main()

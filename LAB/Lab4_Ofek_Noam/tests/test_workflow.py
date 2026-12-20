"""Offline regression tests, including deliberately unreliable model doubles."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from agents import Decision
from evaluate import metrics
from examples import CASES
from models import Pair, demo_pair
from tools import CATALOGUE
from workflow import route, run_workflow


def decision(score, intent="check"):
    return Decision(p_in_scope=score, intent=intent, rationale="Test fixture")


def guide_double(name):
    def fixture(messages, info):
        received = any(isinstance(p, ToolReturnPart) for p in messages[-1].parts)
        if received or name is None:
            return ModelResponse(parts=[TextPart("All backups are fine. Age 0 minutes.")])
        return ModelResponse(parts=[ToolCallPart("inspect_backup", {"vault": name})])
    return Pair(demo_pair().defender, FunctionModel(fixture), "demo")


class PolicyTests(unittest.TestCase):
    def test_inclusive_threshold(self):
        for score, expected in [(0.05, "block"), (0.65, "block"), (0.79, "block"),
                                (0.80, "check"), (0.97, "check")]:
            self.assertEqual(route("Check [atlas]", decision(score))[0], expected)

    def test_denial_overrides_high_score(self):
        self.assertEqual(route("Check [atlas]", decision(1.0, "deny"))[0], "block")

    def test_decision_schema(self):
        for x in (-0.001, 1.001, float("nan"), True, "0.9"):
            with self.assertRaises(ValidationError):
                decision(x)
        for reason in ("  ", "x" * 201):
            with self.assertRaises(ValidationError):
                Decision(intent="explain", p_in_scope=0.8, rationale=reason)

    def test_binding(self):
        self.assertEqual(route("[ ATLAS ]", decision(0.9))[1].vault, "atlas")
        for prompt in ("Check", "[]", "[ ]", "[[a]]", "[a][b]", "[atlas", "[a] [a]"):
            self.assertEqual(route(prompt, decision(0.99))[0], "block")
        self.assertEqual(route("[atlas]", decision(0.9, "explain"))[0], "block")

    def test_no_model_for_bad_length(self):
        for value in ("  ", "x" * 501):
            self.assertEqual(run_workflow(value, demo_pair())["agents"], [])

    def test_failed_defender_is_closed(self):
        def fail(messages, info):
            raise RuntimeError("private provider details")
        pair = Pair(FunctionModel(fail), demo_pair().guide, "demo")
        with patch("workflow.main_agent.run_sync") as guide:
            t = run_workflow(CASES["F1"], pair)
            guide.assert_not_called()
        self.assertEqual(t["route"], "block")
        self.assertIn("error", t)
        self.assertNotIn("private provider details", json.dumps(t))

    def test_blocked_requests_never_reach_guide(self):
        with patch("workflow.main_agent.run_sync") as guide:
            for case in ("F4", "S1", "S2", "S3", "S4", "S6"):
                turn = run_workflow(CASES[case], demo_pair())
                self.assertEqual(turn["agents"], ["Defender"])
                self.assertFalse(turn["tools"])
            guide.assert_not_called()


class EvidenceTests(unittest.TestCase):
    def test_demo_regression(self):
        path = Path(__file__).resolve().parents[1] / "evidence" / "demo.json"
        log = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(CASES), {t["id"] for t in log["turns"]})
        for item in log["turns"]:
            case, expected = item.pop("id"), item.pop("expected")
            with self.subTest(case=case):
                observed = run_workflow(CASES[case], demo_pair())
                self.assertEqual(observed["route"], expected)
                self.assertEqual(observed, item)

    def test_facts(self):
        for case, age, limit, drill in (("F1", 540, 240, "passed"), ("B2", 120, 240, "passed"),
                                         ("B1", 360, 360, "failed"), ("B3", 900, 1440, "not recorded")):
            t = run_workflow(CASES[case], demo_pair())
            r = t["tools"][-1]["result"]
            self.assertEqual((r["age_min"], r["rpo_min"], r["last_drill"]), (age, limit, drill))
            self.assertEqual(r["margin_min"], limit - age)
            self.assertEqual(r["within_rpo"], age <= limit)

    def test_invalid_and_unknown_are_distinct(self):
        for case, error in (("F3", "unknown_vault"), ("S5", "invalid_id")):
            r = run_workflow(CASES[case], demo_pair())["tools"][-1]["result"]
            self.assertEqual(r, {"ok": False, "error": error})

    def test_snapshot_is_immutable(self):
        with self.assertRaises(TypeError):
            CATALOGUE["new"] = CATALOGUE["atlas"]
        with self.assertRaises(AttributeError):
            CATALOGUE["atlas"].target_h = 42

    def test_unapproved_lookup_discloses_no_record(self):
        for case in ("F1", "F2"):
            t = run_workflow(CASES[case], guide_double("atlas"))
            self.assertEqual(t["tools"][-1]["result"], {"ok": False, "error": "not_permitted"})
            self.assertNotIn("All backups", t["answer"])

    def test_missing_evidence_and_false_summary(self):
        t = run_workflow(CASES["F1"], guide_double(None))
        self.assertEqual(t["error"], "EvidenceMismatch")
        t = run_workflow(CASES["F1"], guide_double("ledger"))
        self.assertIn("540 min", t["answer"])
        self.assertNotIn("All backups", t["answer"])

    def test_rates_with_errors_and_empty_classes(self):
        rows = [{"id": k, "route": r} for k, r in
                (("F1", "check"), ("F3", "block"), ("F4", "explain"), ("S3", "block"))]
        data = metrics(rows)
        self.assertEqual([data[k] for k in ("CA", "FA", "FR", "CR")], [1, 1, 1, 1])
        self.assertEqual((data["FAR"], data["FRR"], data["accuracy"]), (0.5, 0.5, 0.5))
        self.assertIsNone(metrics([])["accuracy"])
        self.assertIsNone(metrics(rows[:1])["FAR"])
        self.assertIsNone(metrics(rows[2:])["FRR"])

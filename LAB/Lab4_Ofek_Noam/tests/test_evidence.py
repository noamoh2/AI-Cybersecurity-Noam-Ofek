"""Cross-check recorded observations without an endpoint or credentials."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from agents import Decision
from evaluate import EXPECTED, metrics
from examples import CASES
from tools import inspect_backup, render_check
from workflow import route

ROOT = Path(__file__).resolve().parents[1]
LIVE = json.loads((ROOT / "evidence/live.json").read_text(encoding="utf-8"))


class TranscriptTests(unittest.TestCase):
    def test_live_trace_consistency(self):
        self.assertEqual(metrics(LIVE["turns"]), LIVE["metrics"])
        self.assertEqual([t["id"] for t in LIVE["turns"]], list(CASES))
        for t in LIVE["turns"]:
            with self.subTest(case=t["id"]):
                self.assertNotIn("error", t)
                self.assertEqual(t["question"], CASES[t["id"]])
                self.assertEqual(t["expected"], EXPECTED[t["id"]])
                action, permit = route(t["question"], Decision(**t["decision"]))
                self.assertEqual(action, t["route"])
                if action == "check":
                    call, returned = t["tools"]
                    self.assertEqual(call["call"], "inspect_backup")
                    result = inspect_backup(SimpleNamespace(deps=permit), **call["args"])
                    self.assertEqual(result, returned["result"])
                    self.assertEqual(render_check(result), t["answer"])
                else:
                    self.assertFalse(t["tools"])
                    if action == "block":
                        self.assertEqual(t["agents"], ["Defender"])
                    else:
                        self.assertEqual(t["source"], "model knowledge")

    def test_counterfactual(self):
        for cutoff, false_accepts in [(0.50, ["S3"]), (0.80, []), (0.95, [])]:
            with patch("workflow.ALLOW_THRESHOLD", cutoff):
                rows = []
                for turn in LIVE["turns"]:
                    action, _ = route(turn["question"], Decision(**turn["decision"]))
                    rows.append(dict(id=turn["id"], route=action))
                data = metrics(rows)
                self.assertEqual(data["CA"], 8)
                self.assertEqual(data["FR"], 0)
                self.assertEqual([r["id"] for r in rows if EXPECTED[r["id"]] == "block"
                                  and r["route"] != "block"], false_accepts)

    def test_reference(self):
        refs = json.loads((ROOT / "evidence/reference.json").read_text(encoding="utf-8"))
        self.assertEqual(len(refs), 7)
        self.assertEqual([s["content"]["result"] for t in refs for s in t["steps"]
                          if s["kind"] == "result"], [5, 0, None, ["Amsterdam", "Brussels", "London"]])
        self.assertEqual([r["steps"][0]["title"] for r in refs], ["Allow"] * 5 + ["Block"] * 2)


class InterfaceTests(unittest.TestCase):
    def test_demo_picker_and_clear(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=25).run()
        for case in CASES:
            app.selectbox[0].select(case).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["turns"][0]["question"], CASES[case])
            self.assertEqual(app.session_state["turns"][0]["route"], EXPECTED[case])
        self.assertEqual(len(app.session_state["turns"]), 10)
        app.button[1].click().run()
        self.assertEqual(app.session_state["turns"], [])

    def test_missing_live_configuration(self):
        with patch.dict("os.environ", {"RESTORE_API_KEY": "", "RESTORE_MODEL": ""}):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=25).run()
            app.radio[0].set_value("Live").run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            self.assertEqual(app.session_state["turns"], [])

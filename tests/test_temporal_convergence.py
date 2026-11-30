import copy
import json
import tempfile
import unittest
from pathlib import Path

from phichronos.chronos_witness import family
from phichronos.future_horizon import GENESIS, entry, freeze, plan
from phichronos.prediction_observatory import _digest
from phichronos.temporal_convergence import causal_forecast, load_genesis, memory_draft


def fixture():
    f = family("example", [{"trial_id": "a", "count": 10}])
    p = plan("a", 10)
    a = entry("a", "plan", p, GENESIS)
    b = entry("a", "forecast", freeze(p, [.9]*10), a["digest"])
    c = entry("a", "reserved", {"forecast_pin": b["digest"]}, b["digest"])
    d = entry("a", "outcomes", [1]*10, c["digest"])
    return f, _digest(f), {"a": [a, b, c, d]}, {
        "a": {"plan": a["digest"], "forecast": b["digest"], "last": d["digest"]}}


def causal_request():
    return {"outputs": [0, 0, 1, 1], "transitions": [[2, 1], [3, 0], [0, 3], [1, 2]],
            "queries": [{"start": 0, "actions": [0]}, {"start": 3, "actions": [0, 1]},
                        {"start": 1, "actions": []}, {"start": 2, "actions": [1]}]}


class ConvergenceTests(unittest.TestCase):
    def test_memory_draft_held_and_minimal(self):
        p = memory_draft(*fixture(), "a"*32)
        content = json.loads(p["content"])
        self.assertTrue(content["conditional_corrected_rejection"])
        self.assertEqual(content["confirmatory_status"], "held")
        self.assertFalse(content["retrocausality_established"])
        self.assertFalse(content["timing_verified"])
        self.assertEqual(content["authority"], "NONE")
        self.assertNotIn("outcomes", content)
        self.assertNotIn("probabilities", content)
        self.assertEqual(p["source_ref"], "urn:sha256:" + content["source_bundle_digest"])
        self.assertNotIn("approve_sha256", p)

    def test_missing_family_is_held(self):
        f, pin, _, _ = fixture()
        p = memory_draft(f, pin, {}, {"a": {"plan": None, "forecast": None, "last": None}}, "b"*32)
        result = json.loads(p["content"])
        self.assertEqual(result["counts"]["missing"], 1)
        self.assertIsNone(result["conditional_corrected_rejection"])

    def test_tamper_refused(self):
        f, pin, ex, pins = fixture()
        ex["a"][-1]["payload"][0] = 0
        with self.assertRaises(ValueError):
            memory_draft(f, pin, ex, pins, "a"*32)

    def test_explicit_target(self):
        for bad in ("", "auto", None, "z"*32):
            with self.assertRaises(ValueError):
                memory_draft(*fixture(), bad)

    def test_deterministic_and_bound_to_bundle(self):
        args = fixture()
        self.assertEqual(memory_draft(*args, "a"*32), memory_draft(*args, "a"*32))
        self.assertNotEqual(memory_draft(*args, "a"*32), memory_draft(*args, "b"*32))

    def test_source_drift_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "experiments"
            path.mkdir()
            (path / "phi_genesis_002.py").write_text("raise RuntimeError('must not execute')")
            with self.assertRaisesRegex(ValueError, "source differs"):
                load_genesis(tmp)

    def test_reject_answer_fields_and_bad_observations(self):
        for key, value in (("outcomes", [1]), ("transitions", [[0]]), ("outputs", [True])):
            req = causal_request()
            req[key] = value
            with self.assertRaises(ValueError):
                causal_forecast("unused", req)

    def test_reject_invalid_query(self):
        req = causal_request()
        req["queries"][0]["actions"] = [2]
        with self.assertRaises(ValueError):
            causal_forecast("unused", req)

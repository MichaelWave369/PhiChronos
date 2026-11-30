import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from phichronos.chronos_witness import audit, critical_hits, family, power
from phichronos.future_horizon import Horizon, plan
from phichronos.prediction_observatory import _digest


class ChronosWitnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h = Horizon(Path(tmp.name) / "family.db")
        self.addCleanup(self.h.close)
        self.f = family("family1", [{"trial_id": t, "count": 10} for t in ("b", "a")])
        self.pin = _digest(self.f)
        self.exports = {}
        self.pins = {t: {"plan": None, "forecast": None, "last": None}
                     for t in ("a", "b")}

    def collect(self, trial):
        rows = self.h.records(trial)
        self.exports[trial] = rows
        self.pins[trial] = {"plan": rows[0]["digest"],
                            "forecast": next((r["digest"] for r in rows
                                              if r["stage"] == "forecast"), None),
                            "last": rows[-1]["digest"]}

    def complete(self, trial, bits):
        self.h.preregister(plan(trial, 10))
        f = self.h.forecast(trial, [.9]*10)
        with patch("phichronos.future_horizon.secrets.randbits", side_effect=bits):
            self.h.generate(trial, f["digest"])
        self.collect(trial)

    def report(self):
        return audit(self.f, self.pin, self.exports, self.pins)

    def test_complete_and_corrected(self):
        self.complete("a", [1]*10)
        self.complete("b", [1]*9+[0])
        r = self.report()
        self.assertTrue(r["declared_family_complete"])
        self.assertTrue(r["any_corrected_rejection"])
        self.assertTrue(r["trials"][0]["bonferroni_pass"])
        self.assertFalse(r["trials"][1]["bonferroni_pass"])
        self.assertFalse(r["trial_family_completeness_verified"])
        self.assertFalse(r["witness_identity_verified"])

    def test_missing_holds_even_with_hit(self):
        self.complete("a", [1]*10)
        r = self.report()
        self.assertEqual(r["counts"]["missing"], 1)
        self.assertIsNone(r["any_corrected_rejection"])
        self.assertEqual(r["confirmatory_status"], "held")

    def test_aborted_retained(self):
        self.complete("a", [1]*10)
        self.h.preregister(plan("b", 10))
        self.h.abort("b", "isolation failure")
        self.collect("b")
        r = self.report()
        self.assertEqual(r["counts"]["aborted"], 1)
        self.assertEqual(r["trials"][1]["abort_reason"], "isolation failure")
        self.assertIsNone(r["any_corrected_rejection"])

    def test_incomplete_retained(self):
        self.h.preregister(plan("a", 10))
        self.collect("a")
        self.assertEqual(self.report()["counts"]["incomplete"], 1)

    def test_unregistered_and_missing_pins(self):
        self.exports["extra"] = []
        with self.assertRaises(ValueError):
            self.report()
        del self.exports["extra"]
        del self.pins["a"]
        with self.assertRaises(ValueError):
            self.report()

    def test_family_tamper(self):
        self.f["trials"][0]["count"] = 11
        with self.assertRaises(ValueError):
            self.report()

    def test_chain_and_pin_tamper(self):
        self.complete("a", [1]*10)
        orig = copy.deepcopy(self.exports["a"])
        self.exports["a"][-1]["payload"][0] = 0
        with self.assertRaises(ValueError):
            self.report()
        self.exports["a"] = orig
        self.pins["a"]["last"] = "f"*64
        with self.assertRaises(ValueError):
            self.report()

    def test_truncation_and_disappearance(self):
        self.complete("a", [1]*10)
        orig = self.exports["a"]
        self.exports["a"] = orig[:-1]
        with self.assertRaises(ValueError):
            self.report()
        del self.exports["a"]
        with self.assertRaises(ValueError):
            self.report()

    def test_exact_threshold_and_power(self):
        self.assertIsNone(critical_hits(6, 1))
        self.assertEqual(critical_hits(10, 1), 10)
        self.assertEqual(critical_hits(10, 2), 10)
        self.assertIsNone(critical_hits(10, 100))
        self.assertAlmostEqual(power(10, 2, .8)["power"], .8**10)
        self.assertAlmostEqual(power(10, 2, .5)["power"], 1/1024)
        self.assertEqual(power(10, 100, 1)["power"], 0)
        self.assertEqual(power(10, 2, 1)["power"], 1)
        self.assertGreater(power(369, 3, .6)["power"], power(90, 3, .6)["power"])

    def test_duplicate_and_invalid_specs(self):
        for rows in ([], [{"trial_id": "a", "count": True}],
                     [{"trial_id": "a", "count": 10}]*2):
            with self.assertRaises(ValueError):
                family("bad", rows)
        for q in (True, float("nan"), .49, 1.1):
            with self.assertRaises(ValueError):
                power(10, 2, q)

    def test_family_canonical_order(self):
        self.assertEqual(family("family1", list(reversed(self.f["trials"]))), self.f)

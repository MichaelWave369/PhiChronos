import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from phichronos.future_horizon import Horizon, binomial_tail, freeze, plan, score


class FutureHorizonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "horizon.db"
        self.h = Horizon(self.path)
        self.addCleanup(lambda: self.h.close())
        self.p = plan("trial1", 10)
        self.a = self.h.preregister(self.p)

    def frozen(self):
        return self.h.forecast("trial1", [.9]*10)

    def test_exact_tail_and_threshold(self):
        self.assertEqual(binomial_tail(10, 10), 1/1024)
        self.assertEqual(binomial_tail(10, 9), 11/1024)
        f = freeze(self.p, [.9]*10)
        self.assertTrue(score(self.p, f, [1]*10)["reject_null"])
        self.assertFalse(score(self.p, f, [1]*9+[0])["reject_null"])
        self.assertEqual(binomial_tail(10, 0), 1)
        self.assertEqual(binomial_tail(10000, 10000), 0.0)
        self.assertGreater(int(score(plan("large", 10000),
                                    freeze(plan("large", 10000), [.9]*10000),
                                    [1]*10000)["p_value_numerator"]), 0)

    def test_scores_and_limits(self):
        f = freeze(self.p, [.9]*10)
        r = score(self.p, f, [1]*10)
        self.assertAlmostEqual(r["brier"], .01)
        self.assertEqual(r["hits"], 10)
        self.assertFalse(r["timing_verified"])
        self.assertFalse(r["entropy_independence_verified"])
        self.assertFalse(r["trial_family_completeness_verified"])
        self.assertGreaterEqual(r["wilson95"][0], 0)
        self.assertLessEqual(r["wilson95"][1], 1)

    def test_plan_and_forecast_validation(self):
        for n in (True, 0, 10001):
            with self.assertRaises(ValueError):
                plan("x", n)
        p = dict(self.p, alpha=.05)
        with self.assertRaises(ValueError):
            freeze(p, [.9]*10)
        for values in ([.5]*10, [True]*10, [float("nan")]*10, [.9]*9):
            with self.assertRaises(ValueError):
                freeze(self.p, values)

    def test_outcome_validation(self):
        f = freeze(self.p, [.9]*10)
        for bits in ([True]*10, [2]*10, [1]*9):
            with self.assertRaises(ValueError):
                score(self.p, f, bits)

    def test_generation_gate(self):
        with patch("phichronos.future_horizon.secrets.randbits") as rng:
            with self.assertRaises(ValueError):
                self.h.generate("trial1", "a"*64)
            rng.assert_not_called()
            f = self.frozen()
            with self.assertRaises(ValueError):
                self.h.generate("trial1", "a"*64)
            rng.assert_not_called()
            rng.return_value = 1
            self.h.generate("trial1", f["digest"])
            self.assertEqual(rng.call_count, 10)
            with self.assertRaises(ValueError):
                self.h.generate("trial1", f["digest"])
            self.assertEqual(rng.call_count, 10)

    def test_reservation_before_entropy(self):
        f = self.frozen()
        def entropy(_):
            observer = Horizon(self.path)
            try:
                self.assertEqual(observer.records("trial1")[-1]["stage"], "reserved")
            finally:
                observer.close()
            return 0
        with patch("phichronos.future_horizon.secrets.randbits", side_effect=entropy):
            self.h.generate("trial1", f["digest"])
        r = self.h.audit("trial1", self.a["digest"], f["digest"])
        self.assertEqual(r["hits"], 0)
        self.assertTrue(r["generation_order_recorded"])

    def test_crash_and_no_redraw(self):
        f = self.frozen()
        with patch("phichronos.future_horizon.secrets.randbits", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                self.h.generate("trial1", f["digest"])
        self.h.close()
        self.h = Horizon(self.path)
        self.assertEqual(self.h.records("trial1")[-1]["stage"], "reserved")
        with patch("phichronos.future_horizon.secrets.randbits") as rng:
            with self.assertRaises(ValueError):
                self.h.generate("trial1", f["digest"])
            rng.assert_not_called()
        self.h.abort("trial1", "entropy interrupted")
        self.assertEqual(self.h.records("trial1")[-1]["stage"], "abort")
        with self.assertRaises(ValueError):
            self.h.audit("trial1", self.a["digest"], f["digest"])

    def test_pin_and_duplicate(self):
        f = self.frozen()
        with self.assertRaises(ValueError):
            self.h.preregister(self.p)
        with self.assertRaises(ValueError):
            self.frozen()
        self.h.generate("trial1", f["digest"])
        with self.assertRaises(ValueError):
            self.h.audit("trial1", "b"*64, f["digest"])
        with self.assertRaises(ValueError):
            self.h.abort("trial1", "unfavorable")
        self.assertTrue(self.h.audit("trial1", self.a["digest"], f["digest"])["pins_match"])

    def test_tamper(self):
        self.frozen()
        self.h.db.execute("UPDATE horizon SET record='{}' WHERE seq=1")
        with self.assertRaises(ValueError):
            self.h.records("trial1")

    def test_abort_before_forecast(self):
        self.h.abort("trial1", "isolation failed")
        with self.assertRaises(ValueError):
            self.frozen()
        self.assertEqual(len(self.h.records("trial1")), 2)

    def test_distinct_trials(self):
        self.frozen()
        self.h.preregister(plan("trial2", 3))
        self.assertEqual(len(self.h.records("trial1")), 2)
        self.assertEqual(len(self.h.records("trial2")), 1)

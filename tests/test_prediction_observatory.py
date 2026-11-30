import copy
import unittest
from phichronos.prediction_observatory import demo, evaluate, register, seal


class ObservatoryTests(unittest.TestCase):
    def setUp(self):
        self.public, self.reveal = seal({"a": 1, "b": 0}, nonce="a"*64)
        self.frozen = register(self.public, {"a": .8, "b": .2})

    def test_scores(self):
        result = evaluate(self.public, self.frozen, self.reveal)
        self.assertAlmostEqual(result["brier"], .04)
        self.assertAlmostEqual(result["brier_skill"], .84)
        self.assertFalse(result["timing_verified"])
        self.assertFalse(result["blindness_verified"])

    def test_baseline_and_worst(self):
        for p, q, loss in [(.5, .5, .25), (0, 1, 1), (1, 0, 0)]:
            with self.subTest(p=p, q=q):
                f = register(self.public, {"a": p, "b": q})
                self.assertEqual(evaluate(self.public, f, self.reveal)["brier"], loss)

    def test_tampered_outcome(self):
        self.reveal["outcomes"]["a"] = 0
        with self.assertRaises(ValueError):
            evaluate(self.public, self.frozen, self.reveal)

    def test_tampered_forecast(self):
        self.frozen["probabilities"]["a"] = 1
        with self.assertRaises(ValueError):
            evaluate(self.public, self.frozen, self.reveal)

    def test_manifest_binding(self):
        other, reveal = seal({"a": 1, "b": 0}, nonce="b"*64)
        with self.assertRaises(ValueError):
            evaluate(other, self.frozen, reveal)

    def test_complete_coverage(self):
        for p in [{"a": .5}, {"a": .5, "b": .5, "c": .5}]:
            with self.assertRaises(ValueError):
                register(self.public, p)

    def test_probability_validation(self):
        for p in [True, float("nan"), float("inf"), -.1, 1.1, "0.5"]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                register(self.public, {"a": p, "b": .5})

    def test_manifest_has_no_answers(self):
        self.assertEqual(set(self.public), {"scope", "event_ids", "commitment"})
        bad = copy.deepcopy(self.public)
        bad["outcomes"] = self.reveal["outcomes"]
        with self.assertRaises(ValueError):
            register(bad, {"a": .5, "b": .5})

    def test_invalid_ids_and_outcomes(self):
        for outcomes in [{}, {"a": True}, {"a": 2}, {"": 0}, {"a b": 1}]:
            with self.assertRaises(ValueError):
                seal(outcomes)

    def test_canonical_order_and_nonce(self):
        public, _ = seal({"b": 0, "a": 1}, nonce="a"*64)
        self.assertEqual(public, self.public)
        self.assertEqual(register(public, {"b": .2, "a": .8}), self.frozen)
        other, _ = seal({"a": 1, "b": 0})
        self.assertNotEqual(other["commitment"], public["commitment"])

    def test_demo_not_blind(self):
        result = demo()
        self.assertEqual(result["events"], 4)
        self.assertAlmostEqual(result["brier"], .145)
        self.assertAlmostEqual(result["brier_skill"], .42)
        self.assertFalse(result["blindness_verified"])

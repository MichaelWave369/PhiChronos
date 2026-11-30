import copy
import subprocess
import tempfile
import unittest
from pathlib import Path

from phichronos import chronos_beacon as beacon
from phichronos.chronos_witness import family
from phichronos.first_contact import audit, schedule, schedule_body, failure_body
from phichronos.future_horizon import freeze, plan
from phichronos.prediction_observatory import _digest


class FirstContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.wk, cls.sk, cls.w, cls.s = [root / name for name in ("w.pem", "s.pem", "w.pub", "s.pub")]
        for private, public in ((cls.wk, cls.w), (cls.sk, cls.s)):
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)],
                           check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)],
                           check=True, capture_output=True)

    def setUp(self):
        self.f = family("pilot", [{"trial_id": t, "count": 10} for t in ("a", "b")])
        self.args = (self.f, "fixture", beacon.fingerprint(self.w),
                     beacon.fingerprint(self.s), "synthetic_fixture")
        self.schedule = schedule(*self.args, {"a": 42, "b": 43})
        self.fp, self.sp = _digest(self.f), _digest(self.schedule)
        self.signed = beacon.sign_statement(self.wk, schedule_body(self.schedule))
        self.records = {}
        self.pins = {t: {"forecast": None, "terminal": None} for t in ("a", "b")}

    def report(self):
        return audit(self.f, self.fp, self.schedule, self.sp, self.signed,
                     self.records, self.pins, self.w, self.s)

    def forecast(self, trial):
        m = self.schedule["manifests"][trial]
        f = freeze(plan(trial, 10), [.9]*10)
        r = beacon.sign_statement(self.wk, beacon.forecast_body(m, f))
        self.records[trial] = {"status": "forecast_frozen", "forecast": f, "forecast_receipt": r}
        self.pins[trial]["forecast"] = _digest(r)
        return m, f, r

    def complete(self, trial):
        m, f, r = self.forecast(trial)
        pulse = beacon.sign_statement(self.sk, beacon.pulse_body(m, "ab"*32))
        bits = beacon.outcomes(m, "ab"*32)
        closure = beacon.sign_statement(self.wk, beacon.closure_body(m, f, pulse, bits))
        self.records[trial] = {"status": "completed", "packet": {
            "plan": beacon.sign_statement(self.wk, beacon.plan_body(m)),
            "forecast": f, "forecast_receipt": r, "pulse": pulse, "closure": closure}}
        self.pins[trial]["terminal"] = _digest(closure)

    def abort(self, trial, after_forecast):
        if after_forecast:
            _, f, r = self.forecast(trial)
        else:
            f = r = None
        failure = beacon.sign_statement(self.wk, failure_body(
            self.schedule, trial, "missed_round", self.pins[trial]["forecast"]))
        self.records[trial] = {"status": "aborted", "forecast": f,
                               "forecast_receipt": r, "failure": failure}
        self.pins[trial]["terminal"] = _digest(failure)

    def test_completed_family_still_held(self):
        self.complete("a")
        self.complete("b")
        r = self.report()
        self.assertTrue(r["declared_family_complete"])
        self.assertEqual(r["counts"]["completed"], 2)
        self.assertIsInstance(r["conditional_any_corrected_rejection"], bool)
        self.assertEqual(r["empirical_release"], "HELD")
        self.assertFalse(r["timing_verified"])
        self.assertFalse(r["retrocausality_established"])

    def test_missing_and_frozen(self):
        self.forecast("a")
        r = self.report()
        self.assertEqual(r["counts"]["forecast_frozen"], 1)
        self.assertEqual(r["counts"]["missing"], 1)
        self.assertIsNone(r["conditional_any_corrected_rejection"])

    def test_abort_before_and_after_forecast(self):
        self.abort("a", False)
        self.abort("b", True)
        r = self.report()
        self.assertEqual(r["counts"]["aborted"], 2)
        self.assertIsNone(r["conditional_any_corrected_rejection"])

    def test_round_reuse_and_coverage(self):
        for rounds in ({"a": 42, "b": 42}, {"a": 42}, {"a": 42, "b": 43, "c": 44}):
            with self.assertRaises(ValueError):
                schedule(*self.args, rounds)

    def test_schedule_tamper(self):
        self.schedule["manifests"]["a"]["round"] = 44
        with self.assertRaises(ValueError):
            self.report()

    def test_signature_wrong_role(self):
        self.signed = beacon.sign_statement(self.sk, schedule_body(self.schedule))
        with self.assertRaises(ValueError):
            self.report()

    def test_missing_pinned_record(self):
        self.complete("a")
        del self.records["a"]
        with self.assertRaises(ValueError):
            self.report()

    def test_truncated_terminal(self):
        self.complete("a")
        packet = self.records["a"]["packet"]
        self.records["a"] = {"status": "forecast_frozen", "forecast": packet["forecast"],
                              "forecast_receipt": packet["forecast_receipt"]}
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_forecast_pin(self):
        self.forecast("a")
        self.pins["a"]["forecast"] = "0"*64
        with self.assertRaises(ValueError):
            self.report()

    def test_replayed_abort(self):
        self.abort("a", False)
        self.records["b"] = copy.deepcopy(self.records["a"])
        self.pins["b"] = dict(self.pins["a"])
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_pulse_round(self):
        self.complete("a")
        self.complete("b")
        self.records["a"]["packet"]["pulse"] = self.records["b"]["packet"]["pulse"]
        with self.assertRaises(ValueError):
            self.report()

    def test_unregistered_trial_and_missing_pin(self):
        self.records["extra"] = {}
        with self.assertRaises(ValueError):
            self.report()
        del self.records["extra"]
        del self.pins["a"]
        with self.assertRaises(ValueError):
            self.report()

    def test_explicit_null_not_missing(self):
        self.records["a"] = None
        with self.assertRaises(ValueError):
            self.report()

    def test_rehearsal_end_to_end(self):
        from phichronos.first_contact_rehearsal import rehearse
        from phichronos.temporal_blind import read_json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "new"
            r = rehearse(root)
            self.assertEqual(r["counts"]["completed"], 3)
            self.assertEqual(r["empirical_release"], "HELD")
            self.assertEqual(read_json(root / "anchors.json")["custody"],
                             "same_process_fixture_not_external")
            self.assertEqual(len(list(root.glob("*.pem"))), 0)
            with self.assertRaises(FileExistsError):
                rehearse(root)

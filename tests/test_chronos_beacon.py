import copy
import subprocess
import tempfile
import unittest
from pathlib import Path

from phichronos.chronos_beacon import (
    audit, closure_body, fingerprint, forecast_body, manifest, outcomes,
    plan_body, pulse_body, sign_statement, verify_statement,
)
from phichronos.chronos_witness import family
from phichronos.future_horizon import freeze, plan
from phichronos.prediction_observatory import _digest


class BeaconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        for name in ("witness", "source", "other"):
            private = cls.root / (name + ".pem")
            public = cls.root / (name + ".pub")
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                            "-out", str(private)], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout",
                            "-out", str(public)], check=True, capture_output=True)
        cls.w = cls.root / "witness.pub"
        cls.s = cls.root / "source.pub"
        cls.wk = cls.root / "witness.pem"
        cls.sk = cls.root / "source.pem"

    def setUp(self):
        self.f = family("family1", [{"trial_id": "a", "count": 90},
                                     {"trial_id": "b", "count": 90}])
        self.m = manifest(self.f, "a", "fixture", 42, fingerprint(self.w),
                          fingerprint(self.s), "synthetic_fixture")
        self.fp, self.mp = _digest(self.f), _digest(self.m)
        self.forecast = freeze(plan("a", 90), [.7]*90)
        self.entropy = "ab"*32
        self.pulse = sign_statement(self.sk, pulse_body(self.m, self.entropy))
        self.bits = outcomes(self.m, self.entropy)
        self.packet = {"plan": sign_statement(self.wk, plan_body(self.m)),
                       "forecast": self.forecast,
                       "forecast_receipt": sign_statement(self.wk, forecast_body(self.m, self.forecast)),
                       "pulse": self.pulse,
                       "closure": sign_statement(self.wk, closure_body(self.m, self.forecast,
                                                                        self.pulse, self.bits))}

    def report(self):
        return audit(self.f, self.fp, self.m, self.mp, self.packet, self.w, self.s)

    def test_signed_fixture(self):
        result = self.report()
        self.assertTrue(result["signatures_valid"])
        self.assertEqual(result["outcomes"], self.bits)
        self.assertEqual(result["events"], 90)
        self.assertEqual(result["source_kind"], "synthetic_fixture")
        self.assertEqual(result["confirmatory_status"], "held")
        for flag in ("timing_verified", "blindness_verified", "source_identity_verified",
                     "witness_identity_verified", "external_publication_verified",
                     "entropy_independence_verified", "trial_family_completeness_verified"):
            self.assertFalse(result[flag])

    def test_altered_signature(self):
        sig = self.packet["pulse"]["signature"]
        self.packet["pulse"]["signature"] = ("0" if sig[0] != "0" else "1") + sig[1:]
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_role_key(self):
        self.packet["pulse"] = sign_statement(self.wk, pulse_body(self.m, self.entropy))
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_key_file(self):
        self.w = self.root / "other.pub"
        with self.assertRaises(ValueError):
            self.report()

    def test_pin_mismatch(self):
        self.mp = "0"*64
        with self.assertRaises(ValueError):
            self.report()

    def test_family_pin_mismatch(self):
        self.fp = "0"*64
        with self.assertRaises(ValueError):
            self.report()

    def test_wrong_round_even_if_signed(self):
        other = dict(self.m, round=43)
        self.packet["pulse"] = sign_statement(self.sk, pulse_body(other, self.entropy))
        with self.assertRaises(ValueError):
            self.report()

    def test_forecast_replacement(self):
        self.packet["forecast"] = freeze(plan("a", 90), [.8]*90)
        with self.assertRaises(ValueError):
            self.report()

    def test_closure_replacement(self):
        self.packet["closure"] = sign_statement(
            self.wk, closure_body(self.m, self.forecast, self.pulse, [0]*90))
        with self.assertRaises(ValueError):
            self.report()

    def test_replay_across_trials(self):
        self.m = manifest(self.f, "b", "fixture", 42, fingerprint(self.w),
                          fingerprint(self.s), "synthetic_fixture")
        self.mp = _digest(self.m)
        with self.assertRaises(ValueError):
            self.report()

    def test_expansion(self):
        self.assertEqual(outcomes(self.m, self.entropy), self.bits)
        self.assertEqual(len(self.bits), 90)
        self.assertTrue(all(type(x) is int and x in (0, 1) for x in self.bits))
        self.assertNotEqual(outcomes(self.m, "cd"*32), self.bits)
        self.assertNotEqual(outcomes(dict(self.m, round=43), self.entropy), self.bits)

    def test_manifest_invalid(self):
        for round_number in (0, True, 2**63):
            with self.assertRaises(ValueError):
                manifest(self.f, "a", "fixture", round_number,
                         fingerprint(self.w), fingerprint(self.s), "synthetic_fixture")
        with self.assertRaises(ValueError):
            manifest(self.f, "a", "fixture", 42, fingerprint(self.w),
                     fingerprint(self.w), "synthetic_fixture")
        with self.assertRaises(ValueError):
            manifest(self.f, "missing", "fixture", 42, fingerprint(self.w),
                     fingerprint(self.s), "synthetic_fixture")

    def test_noncanonical_signature_and_domain(self):
        stmt = copy.deepcopy(self.packet["plan"])
        stmt["signature"] = stmt["signature"].upper()
        with self.assertRaises(ValueError):
            verify_statement(self.w, fingerprint(self.w), stmt, plan_body(self.m))
        with self.assertRaises(ValueError):
            verify_statement(self.w, fingerprint(self.w), self.packet["plan"],
                             forecast_body(self.m, self.forecast))

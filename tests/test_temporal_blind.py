import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from phichronos.prediction_observatory import register, seal
from phichronos.temporal_blind import (
    Witness, keeper, read_json, verify_chain, write_new,
)


class TemporalBlindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "witness.sqlite"
        self.w = Witness(self.path)
        self.addCleanup(lambda: self.w.close())
        self.public, self.reveal = seal({"a": 1, "b": 0}, nonce="b"*64)
        self.frozen = register(self.public, {"a": .8, "b": .2})

    def start(self):
        self.w.append("manifest", self.public, self.public)
        return self.w.append("forecast", self.public, self.frozen)["digest"]

    def finish(self):
        pin = self.start()
        self.w.append("reveal", self.public, self.reveal, pin)
        return pin

    def test_full_chain(self):
        pin = self.finish()
        result = verify_chain(self.public, self.frozen, self.reveal,
                              self.w.receipts(self.public), pin)
        self.assertAlmostEqual(result["brier"], .04)
        self.assertTrue(result["witness_chain_valid"])
        self.assertTrue(result["forecast_pin_matches"])
        self.assertFalse(result["timing_verified"])
        self.assertFalse(result["blindness_verified"])
        self.assertFalse(result["witness_independence_verified"])

    def test_restart(self):
        pin = self.start()
        self.w.close()
        self.w = Witness(self.path)
        self.w.append("reveal", self.public, self.reveal, pin)
        self.assertEqual(len(self.w.receipts(self.public)), 3)

    def test_reveal_before_forecast(self):
        self.w.append("manifest", self.public, self.public)
        with self.assertRaises(ValueError):
            self.w.append("reveal", self.public, self.reveal, "a"*64)
        self.assertEqual(len(self.w.receipts(self.public)), 1)

    def test_duplicate_and_replacement(self):
        self.start()
        with self.assertRaises(ValueError):
            self.w.append("forecast", self.public, self.frozen)
        self.assertEqual(len(self.w.receipts(self.public)), 2)

    def test_wrong_pin_and_tampered_reveal(self):
        pin = self.start()
        with self.assertRaises(ValueError):
            self.w.append("reveal", self.public, self.reveal, "a"*64)
        bad = copy.deepcopy(self.reveal)
        bad["outcomes"]["a"] = 0
        with self.assertRaises(ValueError):
            self.w.append("reveal", self.public, bad, pin)
        self.assertEqual(len(self.w.receipts(self.public)), 2)
        self.w.append("reveal", self.public, self.reveal, pin)

    def test_wrong_external_pin(self):
        self.finish()
        with self.assertRaises(ValueError):
            verify_chain(self.public, self.frozen, self.reveal,
                         self.w.receipts(self.public), "a"*64)

    def test_receipt_tamper(self):
        pin = self.finish()
        rows = self.w.receipts(self.public)
        rows[1]["previous"] = "a"*64
        with self.assertRaises(ValueError):
            verify_chain(self.public, self.frozen, self.reveal, rows, pin)

    def test_database_corruption(self):
        self.start()
        self.w.db.execute("UPDATE journal SET entry='{}' WHERE seq=1")
        with self.assertRaises(ValueError):
            self.w.receipts(self.public)

    def test_session_isolation(self):
        self.start()
        p, r = seal({"a": 1, "b": 0}, nonce="c"*64)
        self.w.append("manifest", p, p)
        self.assertEqual(len(self.w.receipts(p)), 1)
        self.assertEqual(len(self.w.receipts(self.public)), 2)

    def test_random_keeper(self):
        public, reveal = keeper(9)
        self.assertEqual(len(public["event_ids"]), 9)
        self.assertNotIn("outcomes", public)
        self.assertEqual(set(reveal["outcomes"]), set(public["event_ids"]))
        self.assertTrue(all(y in (0, 1) for y in reveal["outcomes"].values()))
        for n in (0, True, 10001):
            with self.assertRaises(ValueError):
                keeper(n)

    def test_strict_json_and_no_overwrite(self):
        path = Path(self.tmp.name) / "data.json"
        write_new(path, {"a": 1})
        with self.assertRaises(FileExistsError):
            write_new(path, {"a": 2})
        self.assertEqual(read_json(path), {"a": 1})
        path.write_text('{"a":1,"a":2}', encoding="utf-8")
        with self.assertRaises(ValueError):
            read_json(path)
        path.write_text('{"a":NaN}', encoding="utf-8")
        with self.assertRaises(ValueError):
            read_json(path)

    def test_separate_cli_processes_and_export_recovery(self):
        root = Path(self.tmp.name)
        def run(*args, ok=True):
            result = subprocess.run(
                [sys.executable, "-m", "phichronos.temporal_blind", *map(str, args)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            return result.stdout
        public, private = root / "public.json", root / "private.json"
        probs, frozen = root / "probabilities.json", root / "forecast.json"
        db = root / "cli.sqlite"
        m, f, r = (root / (stage + ".json") for stage in ("m", "f", "r"))
        run("keeper", 9, public, private)
        write_new(probs, {i: .5 for i in read_json(public)["event_ids"]})
        run("witness", db, "manifest", public, public, m)
        run("predict", public, probs, frozen)
        write_new(f, {"occupied": True})
        run("witness", db, "forecast", public, frozen, f, ok=False)
        recovered = root / "recovered.json"
        run("export", db, public, "forecast", recovered)
        pin = read_json(recovered)["digest"]
        run("witness", db, "reveal", public, private, r, "--forecast-pin", pin)
        result = run("audit", public, frozen, private, m, recovered, r, pin)
        import json
        report = json.loads(result)
        self.assertEqual(report["brier"], .25)
        self.assertTrue(report["forecast_pin_matches"])
        self.assertFalse(report["blindness_verified"])

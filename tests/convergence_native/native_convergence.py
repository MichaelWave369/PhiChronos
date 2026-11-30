"""Required dedicated CI lane: actual pinned upstream modules, disposable memory only."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from phichronos.temporal_convergence import causal_forecast, memory_draft
from test_temporal_convergence import fixture, causal_request
from phimemory9.core import MemoryEngine, MemoryError9
from phimemory9.governance import validate_plan, fingerprint, review, apply


class NativeConvergence(unittest.TestCase):
    def test_native_genesis_control(self):
        result = causal_forecast(os.environ["PHIGENESIS_ROOT"], causal_request())
        self.assertEqual(result["observed_states"], 4)
        self.assertEqual(result["abstract_states"], 2)
        self.assertEqual(result["predictions"], [1, 0, 0, 1])
        self.assertFalse(result["random_future_prediction"])

    def test_native_memory_approval_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = MemoryEngine(Path(tmp) / "disposable.sqlite")
            try:
                blob = engine.create_blob("Synthetic Chronos evidence only")
                draft = memory_draft(*fixture(), blob)
                self.assertEqual(validate_plan(draft), draft)
                reviewed = review(engine, draft)
                self.assertFalse(reviewed["previously_applied"])
                with self.assertRaises(MemoryError9):
                    apply(engine, draft, "0"*64)
                # Deliberate test-only explicit approval; never run on a user DB.
                result = apply(engine, draft, reviewed["sha256"])
                memory = engine.memory(result["result"]["memory_id"])
                self.assertEqual(memory["source_ref"], draft["source_ref"])
                self.assertEqual(json.loads(memory["content"])["confirmatory_status"], "held")
                self.assertTrue(engine.verify()["ok"])
                with self.assertRaises(MemoryError9):
                    apply(engine, draft, fingerprint(draft))
            finally:
                engine.close()


if __name__ == "__main__":
    unittest.main()

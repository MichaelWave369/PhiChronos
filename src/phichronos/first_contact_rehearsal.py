"""Disposable First Contact rehearsal. Never an empirical trial."""
import argparse
import json
import subprocess
from pathlib import Path

from phichronos import chronos_beacon as beacon
from phichronos.chronos_witness import family
from phichronos.first_contact import audit, schedule, schedule_body
from phichronos.future_horizon import freeze, plan
from phichronos.prediction_observatory import _digest
from phichronos.temporal_blind import write_new


def rehearse(root):
    root = Path(root)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    # Disposable keys are removed after signing, including on failure.
    import tempfile
    with tempfile.TemporaryDirectory() as private_dir:
        private_dir = Path(private_dir)
        wk, sk = private_dir / "witness.pem", private_dir / "source.pem"
        w, s = root / "witness.pub", root / "source.pub"
        for private, public in ((wk, w), (sk, s)):
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                            "-out", str(private)], check=True, timeout=15)
            subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout",
                            "-out", str(public)], check=True, timeout=15)
        f = family("synthetic_rehearsal", [{"trial_id": t, "count": 36}
                                           for t in ("a", "b", "c")])
        sc = schedule(f, "known_fixture", beacon.fingerprint(w), beacon.fingerprint(s),
                      "synthetic_fixture", {"a": 1, "b": 2, "c": 3})
        signed = beacon.sign_statement(wk, schedule_body(sc))
        records, pins = {}, {}
        for i, (trial, m) in enumerate(sc["manifests"].items(), 1):
            frozen = freeze(plan(trial, m["count"]), [.6, .4] * 18)
            receipt = beacon.sign_statement(wk, beacon.forecast_body(m, frozen))
            entropy = format(i, "064x")
            pulse = beacon.sign_statement(sk, beacon.pulse_body(m, entropy))
            bits = beacon.outcomes(m, entropy)
            closure = beacon.sign_statement(wk, beacon.closure_body(m, frozen, pulse, bits))
            records[trial] = {"status": "completed", "packet": {
                "plan": beacon.sign_statement(wk, beacon.plan_body(m)),
                "forecast": frozen, "forecast_receipt": receipt,
                "pulse": pulse, "closure": closure}}
            pins[trial] = {"forecast": _digest(receipt), "terminal": _digest(closure)}
        anchors = {"family_pin": _digest(f), "schedule_pin": _digest(sc),
                   "custody": "same_process_fixture_not_external"}
        report = audit(f, anchors["family_pin"], sc, anchors["schedule_pin"],
                       signed, records, pins, w, s)
        for name, value in (("family", f), ("schedule", sc), ("signed-schedule", signed),
                            ("records", records), ("pins", pins), ("anchors", anchors),
                            ("report", report)):
            write_new(root / (name + ".json"), value)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory")
    args = parser.parse_args()
    report = rehearse(args.new_directory)
    print(json.dumps({"scope": "synthetic_rehearsal_only", "counts": report["counts"],
                      "empirical_release": report["empirical_release"]}, indent=2))


if __name__ == "__main__":
    main()

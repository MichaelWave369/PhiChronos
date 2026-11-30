"""First Contact: scheduled signed beacon family pilot, not empirical qualification."""
import argparse
import json

from . import chronos_beacon as beacon
from .chronos_witness import validate_family, power
from .prediction_observatory import _digest, _hash, _keys
from .temporal_blind import read_json, write_new

SCOPE = "first_contact_r09"
FAILURES = {"isolation_failure", "publication_failure", "provider_unavailable",
            "missed_round", "withdrawn", "integrity_failure", "other_documented"}
BLOCKERS = ("native_provider_verification", "independent_key_custody",
            "trusted_forecast_publication_before_pulse", "entropy_independence",
            "participant_consent_and_isolation", "external_attempt_registry",
            "independent_replication")


def schedule(family, source_id, witness_key, source_key, source_kind, rounds):
    validate_family(family)
    ids = {r["trial_id"] for r in family["trials"]}
    if not isinstance(rounds, dict) or set(rounds) != ids:
        raise ValueError("round schedule must cover every registered trial")
    manifests = {}
    for trial in sorted(ids):
        manifests[trial] = beacon.manifest(family, trial, source_id, rounds[trial],
                                           witness_key, source_key, source_kind)
    if len({m["round"] for m in manifests.values()}) != len(ids):
        raise ValueError("pulse reuse within family forbidden")
    return {"scope": SCOPE, "family_digest": _digest(family),
            "manifests": manifests, "policy": "all_trials_no_replacement"}


def validate_schedule(family, s):
    _keys(s, ("scope", "family_digest", "manifests", "policy"))
    validate_family(family)
    ids = {r["trial_id"] for r in family["trials"]}
    manifests = s["manifests"]
    if not isinstance(manifests, dict) or set(manifests) != ids:
        raise ValueError("manifest coverage mismatch")
    for trial, m in manifests.items():
        beacon.validate_manifest(family, m)
        if m["trial_id"] != trial:
            raise ValueError("manifest assigned to wrong trial")
    first = manifests[sorted(ids)[0]]
    expected = schedule(family, first["source_id"], first["witness_key"],
                        first["source_key"], first["source_kind"],
                        {t: m["round"] for t, m in manifests.items()})
    if _digest(s) != _digest(expected):
        raise ValueError("schedule mismatch")


def schedule_body(s):
    return {"scope": SCOPE, "kind": "schedule", "schedule_digest": _digest(s)}


def failure_body(s, trial, reason, forecast_pin):
    if trial not in s["manifests"] or reason not in FAILURES:
        raise ValueError("invalid failure record")
    if forecast_pin is not None:
        _hash(forecast_pin)
    return {"scope": SCOPE, "kind": "abort", "schedule_digest": _digest(s),
            "manifest_digest": _digest(s["manifests"][trial]),
            "reason": reason, "forecast_receipt_pin": forecast_pin}


def audit(family, family_pin, s, schedule_pin, signed_schedule,
          records, pins, witness_public, source_public):
    _hash(family_pin)
    _hash(schedule_pin)
    validate_schedule(family, s)
    if _digest(family) != family_pin or _digest(s) != schedule_pin:
        raise ValueError("family or schedule pin mismatch")
    manifests = s["manifests"]
    ids = set(manifests)
    first = manifests[sorted(ids)[0]]
    beacon.verify_statement(witness_public, first["witness_key"], signed_schedule,
                            schedule_body(s))
    if beacon.fingerprint(source_public) != first["source_key"]:
        raise ValueError("source key mismatch")
    if not isinstance(records, dict) or not isinstance(pins, dict):
        raise ValueError("expected record and pin mappings")
    if set(records) - ids or set(pins) != ids:
        raise ValueError("unexpected trial or missing pin declaration")
    rows = []
    for trial in sorted(ids):
        m = manifests[trial]
        pin = pins[trial]
        _keys(pin, ("forecast", "terminal"))
        for value in pin.values():
            if value is not None:
                _hash(value)
        record = records.get(trial)
        row = {"trial_id": trial, "round": m["round"],
               "conditional_bonferroni_pass": None}
        if record is None:
            if trial in records or any(v is not None for v in pin.values()):
                raise ValueError("pinned or malformed record missing")
            row["status"] = "missing"
        else:
            if not isinstance(record, dict):
                raise ValueError("invalid trial record")
            status = record.get("status")
            if status == "completed":
                _keys(record, ("status", "packet"))
                packet = record["packet"]
                _keys(packet, ("plan", "forecast", "forecast_receipt", "pulse", "closure"))
                if pin["forecast"] != _digest(packet["forecast_receipt"]) or pin["terminal"] != _digest(packet["closure"]):
                    raise ValueError("completed receipt pin mismatch")
                result = beacon.audit(family, family_pin, m, _digest(m), packet,
                                      witness_public, source_public)
                row.update(status=status, conditional_bonferroni_pass=result["conditional_bonferroni_pass"],
                           score={k: result[k] for k in ("events", "hits", "accuracy",
                                  "p_value", "p_value_numerator", "p_value_denominator", "brier")})
            elif status in ("forecast_frozen", "aborted"):
                expected_keys = ["status", "forecast", "forecast_receipt"]
                if status == "aborted":
                    expected_keys.append("failure")
                _keys(record, expected_keys)
                f, receipt = record["forecast"], record["forecast_receipt"]
                if f is None or receipt is None:
                    if status != "aborted" or f is not None or receipt is not None or pin["forecast"] is not None:
                        raise ValueError("incomplete forecast evidence")
                else:
                    beacon.verify_statement(witness_public, m["witness_key"], receipt,
                                            beacon.forecast_body(m, f))
                    if _digest(receipt) != pin["forecast"]:
                        raise ValueError("forecast pin mismatch")
                if status == "forecast_frozen":
                    if pin["terminal"] is not None:
                        raise ValueError("missing terminal receipt")
                else:
                    failure = record["failure"]
                    _keys(failure, ("body", "signature"))
                    _keys(failure["body"], ("scope", "kind", "schedule_digest",
                                            "manifest_digest", "reason", "forecast_receipt_pin"))
                    reason = failure["body"]["reason"]
                    beacon.verify_statement(witness_public, m["witness_key"], failure,
                                            failure_body(s, trial, reason, pin["forecast"]))
                    if pin["terminal"] != _digest(failure):
                        raise ValueError("abort pin mismatch")
                    row["reason"] = reason
                row["status"] = status
            else:
                raise ValueError("unknown trial status")
        rows.append(row)
    counts = {k: sum(r["status"] == k for r in rows)
              for k in ("completed", "forecast_frozen", "aborted", "missing")}
    complete = counts["completed"] == len(ids)
    return {"scope": SCOPE, "family_digest": family_pin, "schedule_digest": schedule_pin,
            "source_kind": first["source_kind"], "counts": counts,
            "declared_family_complete": complete,
            "conditional_any_corrected_rejection": (
                any(r["conditional_bonferroni_pass"] for r in rows) if complete else None),
            "trials": rows, "empirical_release": "HELD",
            "blockers": list(BLOCKERS), "external_publication_verified": False,
            "timing_verified": False, "blindness_verified": False,
            "entropy_independence_verified": False, "trial_family_completeness_verified": False,
            "retrocausality_established": False, "authority": "NONE"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("schedule")
    for name in ("family", "source_id", "witness_public", "source_public",
                 "source_kind", "rounds", "output"):
        p.add_argument(name)
    a = sub.add_parser("audit")
    for name in ("family", "family_pin", "schedule", "schedule_pin",
                 "signed_schedule", "records", "pins", "witness_public", "source_public"):
        a.add_argument(name)
    w = sub.add_parser("design")
    w.add_argument("events", type=int)
    w.add_argument("trials", type=int)
    w.add_argument("alternative", type=float)
    args = parser.parse_args(argv)
    if args.cmd == "schedule":
        s = schedule(read_json(args.family), args.source_id,
                     beacon.fingerprint(args.witness_public), beacon.fingerprint(args.source_public),
                     args.source_kind, read_json(args.rounds))
        write_new(args.output, s)
        result = {"schedule_digest": _digest(s), "witness_statement": schedule_body(s)}
    elif args.cmd == "audit":
        result = audit(read_json(args.family), args.family_pin, read_json(args.schedule),
                       args.schedule_pin, read_json(args.signed_schedule), read_json(args.records),
                       read_json(args.pins), args.witness_public, args.source_public)
    else:
        result = power(args.events, args.trials, args.alternative)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

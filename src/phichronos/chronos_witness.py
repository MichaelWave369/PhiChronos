"""Chronos Witness: offline family audit and exact multiplicity thresholds."""
import argparse
import json
import math

from .prediction_observatory import ID, _digest, _hash, _keys
from .future_horizon import GENESIS, entry, plan, score, validate_forecast, validate_plan
from .temporal_blind import read_json, write_new

SCOPE = "chronos_witness_family_v1"
MAX_TRIALS = 100


def family(family_id, trials):
    if not isinstance(family_id, str) or ID.fullmatch(family_id) is None:
        raise ValueError("invalid family ID")
    if not isinstance(trials, list) or not 1 <= len(trials) <= MAX_TRIALS:
        raise ValueError("expected 1 to 100 trials")
    specs = []
    seen = set()
    for row in trials:
        _keys(row, ("trial_id", "count"))
        p = plan(row["trial_id"], row["count"])
        if p["trial_id"] in seen:
            raise ValueError("duplicate trial ID")
        seen.add(p["trial_id"])
        specs.append({"trial_id": p["trial_id"], "count": p["count"]})
    return {"scope": SCOPE, "family_id": family_id,
            "trials": sorted(specs, key=lambda x: x["trial_id"]),
            "alpha_numerator": 1, "alpha_denominator": 100,
            "correction": "bonferroni_all_planned",
            "completion_policy": "hold_if_any_missing_incomplete_or_aborted"}


def validate_family(f):
    _keys(f, ("scope", "family_id", "trials", "alpha_numerator",
              "alpha_denominator", "correction", "completion_policy"))
    if _digest(f) != _digest(family(f["family_id"], f["trials"])):
        raise ValueError("family manifest altered")
    return f


def critical_hits(n, m):
    """Smallest hit count meeting exact alpha=1/(100*m), or None."""
    plan("power", n)
    if type(m) is not int or not 1 <= m <= MAX_TRIALS:
        raise ValueError("invalid family size")
    denom = 1 << n
    term = total = 1
    k = n
    if total * 100 * m > denom:
        return None
    while k > 0:
        term = term * k // (n-k+1)
        if (total+term) * 100 * m > denom:
            break
        total += term
        k -= 1
    return k


def power(n, m, alternative):
    """Model-based power assuming IID hit probability alternative."""
    k = critical_hits(n, m)
    if type(alternative) not in (int, float) or not .5 <= alternative <= 1:
        raise ValueError("alternative must be finite and within [.5, 1]")
    if k is None:
        probability = 0.
    elif alternative == 1:
        probability = 1.
    else:
        logp, logq = math.log(alternative), math.log1p(-alternative)
        probability = min(1., math.fsum(
            math.exp(math.lgamma(n+1)-math.lgamma(j+1)-math.lgamma(n-j+1)
                     + j*logp + (n-j)*logq) for j in range(k, n+1)))
    return {"events": n, "family_size": m, "critical_hits": k,
            "assumed_hit_probability": alternative, "power": probability,
            "scope": "model_based_not_empirical"}


def audit_trial(spec, records, pins):
    """Verify an exported Horizon chain and independently supplied stage pins."""
    trial = spec["trial_id"]
    expected_plan = plan(trial, spec["count"])
    if not isinstance(records, list) or len(records) > 4:
        raise ValueError("invalid trial records")
    _keys(pins, ("plan", "forecast", "last"))
    for value in pins.values():
        if value is not None:
            _hash(value)
    if not records:
        if any(v is not None for v in pins.values()):
            raise ValueError("pinned records missing")
        return {"trial_id": trial, "status": "missing", "score": None}
    allowed = [("plan",), ("forecast", "abort"), ("reserved", "abort"),
               ("outcomes", "abort")]
    previous = GENESIS
    forecast = None
    result = None
    stages = []
    for i, row in enumerate(records):
        _keys(row, ("scope", "trial_id", "stage", "payload", "previous", "digest"))
        stage, payload = row["stage"], row["payload"]
        if stage not in allowed[i] or "abort" in stages:
            raise ValueError("invalid stage sequence")
        if _digest(row) != _digest(entry(trial, stage, payload, previous)):
            raise ValueError("trial chain mismatch")
        if stage == "plan":
            validate_plan(payload)
            if _digest(payload) != _digest(expected_plan) or pins["plan"] != row["digest"]:
                raise ValueError("plan or plan pin mismatch")
        elif stage == "forecast":
            validate_forecast(expected_plan, payload)
            if pins["forecast"] != row["digest"]:
                raise ValueError("forecast pin mismatch")
            forecast = payload
        elif stage == "reserved":
            if payload != {"forecast_pin": pins["forecast"]}:
                raise ValueError("reservation mismatch")
        elif stage == "outcomes":
            result = score(expected_plan, forecast, payload)
        elif not isinstance(payload, str) or not payload.strip() or len(payload) > 1000:
            raise ValueError("invalid abort reason")
        previous = row["digest"]
        stages.append(stage)
    if ("forecast" in stages) != (pins["forecast"] is not None):
        raise ValueError("missing or unexpected forecast pin")
    if pins["last"] != previous:
        raise ValueError("last receipt pin mismatch")
    status = {"outcomes": "completed", "abort": "aborted"}.get(stages[-1], "incomplete")
    return {"trial_id": trial, "status": status, "score": result,
            "abort_reason": records[-1]["payload"] if status == "aborted" else None}


def audit(f, family_pin, exports, pins):
    validate_family(f)
    _hash(family_pin)
    if _digest(f) != family_pin:
        raise ValueError("family pin mismatch")
    ids = {s["trial_id"] for s in f["trials"]}
    if not isinstance(exports, dict) or not isinstance(pins, dict):
        raise ValueError("expected trial mappings")
    if set(exports) - ids or set(pins) != ids:
        raise ValueError("unregistered trial or missing pin declaration")
    m = len(ids)
    rows = []
    for spec in f["trials"]:
        trial = spec["trial_id"]
        row = audit_trial(spec, exports.get(trial, []), pins[trial])
        result = row["score"]
        row["bonferroni_pass"] = False
        row["adjusted_p"] = None
        if result is not None:
            a, b = int(result["p_value_numerator"]), int(result["p_value_denominator"])
            row["bonferroni_pass"] = a * 100 * m <= b
            row["adjusted_p"] = min(a*m, b)/b
        rows.append(row)
    complete = all(r["status"] == "completed" for r in rows)
    return {"scope": SCOPE, "family_id": f["family_id"], "planned": m,
            "counts": {s: sum(r["status"] == s for r in rows)
                       for s in ("completed", "aborted", "incomplete", "missing")},
            "family_alpha": .01, "per_trial_alpha": .01/m,
            "family_pin_matches": True, "declared_family_complete": complete,
            "confirmatory_status": "eligible_under_declared_model" if complete else "held",
            "any_corrected_rejection": any(r["bonferroni_pass"] for r in rows) if complete else None,
            "trials": rows, "timing_verified": False, "blindness_verified": False,
            "entropy_independence_verified": False,
            "witness_identity_verified": False,
            "trial_family_completeness_verified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("family_id")
    p.add_argument("specs")
    p.add_argument("output")
    a = sub.add_parser("audit")
    for name in ("family", "family_pin", "exports", "pins"):
        a.add_argument(name)
    w = sub.add_parser("power")
    w.add_argument("events", type=int)
    w.add_argument("family_size", type=int)
    w.add_argument("alternative", type=float)
    args = parser.parse_args(argv)
    if args.cmd == "plan":
        f = family(args.family_id, read_json(args.specs))
        write_new(args.output, f)
        result = {"family_digest": _digest(f)}
    elif args.cmd == "audit":
        result = audit(read_json(args.family), args.family_pin,
                       read_json(args.exports), read_json(args.pins))
    else:
        result = power(args.events, args.family_size, args.alternative)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

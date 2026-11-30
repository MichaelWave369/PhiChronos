"""Future Horizon: preregistered fair-bit forecasting with a one-shot draw.

Local state-machine evidence only; not independent proof of chronology or isolation.
"""
import argparse
import json
import math
import secrets
import sqlite3

from .prediction_observatory import _digest, _hash, _keys, _probability, ID
from .temporal_blind import read_json, write_new

SCOPE = "future_horizon_v1"
ALPHA = 0.01
GENESIS = "0" * 64


def plan(trial_id, count):
    if not isinstance(trial_id, str) or ID.fullmatch(trial_id) is None:
        raise ValueError("invalid trial ID")
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError("count must be 1 to 10000")
    return {"scope": SCOPE, "trial_id": trial_id, "count": count,
            "primary": "one_sided_exact_binomial_hits",
            "null": "independent_fair_bits", "alpha": ALPHA,
            "tie_policy": "reject_0.5", "secondary": "brier_and_wilson95",
            "missing_policy": "abort_no_replacement"}


def validate_plan(p):
    _keys(p, ("scope", "trial_id", "count", "primary", "null", "alpha",
              "tie_policy", "secondary", "missing_policy"))
    if p != plan(p["trial_id"], p["count"]):
        raise ValueError("unsupported or modified plan")
    return p


def freeze(p, probabilities):
    validate_plan(p)
    if not isinstance(probabilities, list) or len(probabilities) != p["count"]:
        raise ValueError("forecast must cover every event")
    values = [_probability(x) for x in probabilities]
    if any(x == .5 for x in values):
        raise ValueError("primary hit test requires a direction for each event")
    body = {"scope": SCOPE, "plan_digest": _digest(p), "probabilities": values}
    return {**body, "digest": _digest(body)}


def validate_forecast(p, f):
    _keys(f, ("scope", "plan_digest", "probabilities", "digest"))
    if f != freeze(p, f["probabilities"]):
        raise ValueError("forecast binding mismatch")


def binomial_tail(n, k):
    """P(X >= k) under Binomial(n, .5), using exact integer arithmetic."""
    if type(n) is not int or type(k) is not int or not 1 <= n <= 10000 or not 0 <= k <= n:
        raise ValueError("invalid binomial arguments")
    term = math.comb(n, k)
    total = term
    for j in range(k, n):
        term = term * (n - j) // (j + 1)
        total += term
    return total / (1 << n)


def score(p, f, bits):
    validate_forecast(p, f)
    if not isinstance(bits, list) or len(bits) != p["count"]:
        raise ValueError("outcome count mismatch")
    if any(type(x) is not int or x not in (0, 1) for x in bits):
        raise ValueError("outcomes must be integer bits")
    probs = f["probabilities"]
    n = p["count"]
    hits = sum(int(x > .5) == y for x, y in zip(probs, bits))
    phat = hits / n
    z = 1.959963984540054
    d = 1 + z*z/n
    center = (phat + z*z/(2*n))/d
    half = z*math.sqrt(phat*(1-phat)/n + z*z/(4*n*n))/d
    tail = binomial_tail(n, hits)
    # Compare exact integers to alpha=1/100 to avoid floating rounding at threshold.
    # For this fixed alpha and finite dyadic probability, <= .01 is unambiguous.
    term = math.comb(n, hits)
    numerator = term
    for j in range(hits, n):
        term = term * (n-j)//(j+1)
        numerator += term
    brier = math.fsum((x-y)**2 for x, y in zip(probs, bits))/n
    return {"scope": SCOPE, "events": n, "hits": hits, "accuracy": phat,
            "p_value": tail, "p_value_numerator": str(numerator),
            "p_value_denominator": str(1 << n),
            "alpha": ALPHA, "reject_null": numerator*100 <= (1 << n),
            "wilson95": [max(0., center-half), min(1., center+half)],
            "brier": brier, "baseline_brier": .25,
            "timing_verified": False, "blindness_verified": False,
            "entropy_independence_verified": False,
            "trial_family_completeness_verified": False}


def entry(trial_id, stage, payload, previous):
    body = {"scope": SCOPE, "trial_id": trial_id, "stage": stage,
            "payload": payload, "previous": previous}
    return {**body, "digest": _digest(body)}


class Horizon:
    """Append-only API with transactional reservation before entropy access.

    A trusted DB owner can still modify or replace the database. External pins
    must be retained independently; this API does not establish trusted time.
    """
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute("""CREATE TABLE IF NOT EXISTS horizon (
            trial TEXT NOT NULL, seq INTEGER NOT NULL, record TEXT NOT NULL,
            PRIMARY KEY(trial, seq))""")

    def close(self):
        self.db.close()

    def records(self, trial):
        rows = self.db.execute("SELECT seq,record FROM horizon WHERE trial=? ORDER BY seq",
                               (trial,)).fetchall()
        result = []
        previous = GENESIS
        allowed = [("plan",), ("forecast", "abort"), ("reserved", "abort"),
                   ("outcomes", "abort")]
        for i, (seq, raw) in enumerate(rows):
            e = json.loads(raw)
            if seq != i or i >= len(allowed) or e.get("stage") not in allowed[i]:
                raise ValueError("invalid journal order")
            if result and result[-1]["stage"] == "abort":
                raise ValueError("entry after abort")
            if e != entry(trial, e["stage"], e["payload"], previous):
                raise ValueError("journal digest mismatch")
            result.append(e)
            previous = e["digest"]
        if result:
            p = validate_plan(result[0]["payload"])
            if p["trial_id"] != trial:
                raise ValueError("trial ID mismatch")
            if len(result) > 1 and result[1]["stage"] == "forecast":
                validate_forecast(p, result[1]["payload"])
            if len(result) > 2 and result[2]["stage"] == "reserved":
                if result[2]["payload"] != {"forecast_pin": result[1]["digest"]}:
                    raise ValueError("reservation pin mismatch")
            if len(result) > 3 and result[3]["stage"] == "outcomes":
                score(p, result[1]["payload"], result[3]["payload"])
            if result[-1]["stage"] == "abort":
                reason = result[-1]["payload"]
                if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
                    raise ValueError("invalid abort record")
        return result

    def _append(self, trial, stage, payload, required, pin=None):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            rows = self.records(trial)
            stages = tuple(e["stage"] for e in rows)
            if stages not in required:
                raise ValueError("duplicate, terminal or out-of-order stage")
            if stage == "plan":
                validate_plan(payload)
                if payload["trial_id"] != trial:
                    raise ValueError("trial mismatch")
            elif stage == "forecast":
                validate_forecast(rows[0]["payload"], payload)
            elif stage == "reserved":
                _hash(pin)
                if pin != rows[1]["digest"] or payload != {"forecast_pin": pin}:
                    raise ValueError("external forecast pin mismatch")
            elif stage == "outcomes":
                score(rows[0]["payload"], rows[1]["payload"], payload)
            elif stage == "abort":
                if not isinstance(payload, str) or not payload.strip() or len(payload) > 1000:
                    raise ValueError("abort reason required")
            e = entry(trial, stage, payload, rows[-1]["digest"] if rows else GENESIS)
            self.db.execute("INSERT INTO horizon VALUES (?, ?, ?)",
                            (trial, len(rows), json.dumps(e, allow_nan=False)))
            self.db.execute("COMMIT")
            return e
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def preregister(self, p):
        validate_plan(p)
        return self._append(p["trial_id"], "plan", p, [()])

    def forecast(self, trial, probabilities):
        rows = self.records(trial)
        if not rows:
            raise ValueError("unknown trial")
        return self._append(trial, "forecast", freeze(rows[0]["payload"], probabilities),
                            [("plan",)])

    def generate(self, trial, pinned_forecast):
        # Commit a one-shot reservation BEFORE the first entropy call.
        self._append(trial, "reserved", {"forecast_pin": pinned_forecast},
                     [("plan", "forecast")], pin=pinned_forecast)
        p = self.records(trial)[0]["payload"]
        # On crash, exception or competing abort, the reservation is irreversible.
        bits = [secrets.randbits(1) for _ in range(p["count"])]
        return self._append(trial, "outcomes", bits, [("plan", "forecast", "reserved")])

    def abort(self, trial, reason):
        return self._append(trial, "abort", reason,
                            [("plan",), ("plan", "forecast"),
                             ("plan", "forecast", "reserved")])

    def audit(self, trial, plan_pin, forecast_pin):
        _hash(plan_pin)
        _hash(forecast_pin)
        rows = self.records(trial)
        if tuple(e["stage"] for e in rows) != ("plan", "forecast", "reserved", "outcomes"):
            raise ValueError("trial not completed")
        if rows[0]["digest"] != plan_pin or rows[1]["digest"] != forecast_pin:
            raise ValueError("external pin mismatch")
        return {**score(rows[0]["payload"], rows[1]["payload"], rows[3]["payload"]),
                "journal_valid": True, "pins_match": True,
                "trial_id": trial, "generation_order_recorded": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("plan")
    a.add_argument("trial")
    a.add_argument("count", type=int)
    for cmd, fields in (("forecast", ("trial", "probabilities")),
                        ("generate", ("trial", "forecast_pin")),
                        ("abort", ("trial", "reason")),
                        ("audit", ("trial", "plan_pin", "forecast_pin")),
                        ("export", ("trial", "output"))):
        s = sub.add_parser(cmd)
        for field in fields:
            s.add_argument(field)
    args = parser.parse_args(argv)
    h = Horizon(args.db)
    try:
        if args.cmd == "plan":
            result = h.preregister(plan(args.trial, args.count))
        elif args.cmd == "forecast":
            result = h.forecast(args.trial, read_json(args.probabilities))
        elif args.cmd == "generate":
            result = h.generate(args.trial, args.forecast_pin)
        elif args.cmd == "abort":
            result = h.abort(args.trial, args.reason)
        elif args.cmd == "audit":
            result = h.audit(args.trial, args.plan_pin, args.forecast_pin)
        else:
            write_new(args.output, h.records(args.trial))
            return
        print(json.dumps(result, indent=2))
    finally:
        h.close()


if __name__ == "__main__":
    main()

"""Synthetic commit/reveal forecasting protocol, not evidence of retrocausality."""
import hashlib
import hmac
import json
import math
import re
import secrets

ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
HEX = re.compile(r"[0-9a-f]{64}")
SCOPE = "synthetic_commit_reveal_v1"


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _keys(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError("unexpected fields")


def _ids(ids):
    if not isinstance(ids, list) or not ids or len(ids) > 10000:
        raise ValueError("expected 1 to 10000 event IDs")
    if any(not isinstance(i, str) or ID.fullmatch(i) is None for i in ids):
        raise ValueError("invalid event ID")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate event ID")
    return sorted(ids)


def _hash(value):
    if not isinstance(value, str) or HEX.fullmatch(value) is None:
        raise ValueError("invalid SHA-256 or nonce")


def _outcomes(outcomes):
    if not isinstance(outcomes, dict):
        raise ValueError("expected outcome mapping")
    ids = _ids(list(outcomes))
    if any(type(outcomes[i]) is not int or outcomes[i] not in (0, 1) for i in ids):
        raise ValueError("outcomes must be integer zero or one")
    return ids


def seal(outcomes, nonce=None):
    """Keeper-only operation; do not expose the returned private reveal."""
    ids = _outcomes(outcomes)
    nonce = secrets.token_hex(32) if nonce is None else nonce
    _hash(nonce)
    reveal = {"scope": SCOPE, "nonce": nonce, "outcomes": dict(outcomes)}
    public = {"scope": SCOPE, "event_ids": ids, "commitment": _digest(reveal)}
    return public, reveal


def _manifest(public):
    _keys(public, ("scope", "event_ids", "commitment"))
    if public["scope"] != SCOPE:
        raise ValueError("wrong scope")
    ids = _ids(public["event_ids"])
    if ids != public["event_ids"]:
        raise ValueError("manifest IDs must be sorted")
    _hash(public["commitment"])
    return ids


def _probability(p):
    if type(p) not in (int, float) or not 0 <= p <= 1 or not math.isfinite(p):
        raise ValueError("probability must be finite and within [0, 1]")
    return float(p)


def register(public, probabilities):
    """Use only public manifest; independently publish receipt before reveal."""
    ids = _manifest(public)
    if not isinstance(probabilities, dict) or set(probabilities) != set(ids):
        raise ValueError("forecast must cover every event exactly once")
    payload = {"scope": SCOPE, "manifest_digest": _digest(public),
               "probabilities": {i: _probability(probabilities[i]) for i in ids}}
    return {**payload, "receipt": _digest(payload)}


def evaluate(public, frozen, reveal):
    """Verify integrity and score all events; does not prove timing or blindness."""
    ids = _manifest(public)
    _keys(reveal, ("scope", "nonce", "outcomes"))
    _hash(reveal["nonce"])
    if reveal["scope"] != SCOPE or _outcomes(reveal["outcomes"]) != ids:
        raise ValueError("reveal scope or coverage mismatch")
    if not hmac.compare_digest(_digest(reveal), public["commitment"]):
        raise ValueError("outcome commitment mismatch")
    _keys(frozen, ("scope", "manifest_digest", "probabilities", "receipt"))
    _hash(frozen["receipt"])
    expected = register(public, frozen["probabilities"])
    if frozen != expected:
        raise ValueError("forecast receipt or manifest mismatch")
    rows = []
    for i in ids:
        p = expected["probabilities"][i]
        y = reveal["outcomes"][i]
        rows.append({"id": i, "probability": p, "outcome": y, "loss": (p-y)**2})
    loss = math.fsum(row["loss"] for row in rows) / len(rows)
    return {"scope": SCOPE, "events": len(rows), "brier": loss,
            "baseline_brier": 0.25, "brier_skill": 1 - loss / 0.25,
            "rows": rows, "timing_verified": False, "blindness_verified": False}


def demo():
    # Public deterministic fixture: explicitly NOT a blinded trial.
    public, reveal = seal({"a": 1, "b": 0, "c": 1, "d": 0}, nonce="0"*64)
    frozen = register(public, {"a": 0.8, "b": 0.2, "c": 0.5, "d": 0.5})
    return evaluate(public, frozen, reveal)


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))

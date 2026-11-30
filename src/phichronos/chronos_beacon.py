"""Chronos Beacon: signed offline pulse contract, not a trusted time service."""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from .chronos_witness import validate_family
from .future_horizon import plan, score, validate_forecast
from .prediction_observatory import ID, _digest, _hash, _keys
from .temporal_blind import read_json, write_new

SCOPE = "chronos_beacon_v1"
ED25519_PREFIX = bytes.fromhex("302a300506032b6570032100")
KINDS = {"synthetic_fixture", "operator_declared_external"}


def _openssl(args):
    try:
        result = subprocess.run(["openssl", *args], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("OpenSSL unavailable or timed out") from exc
    if result.returncode:
        raise ValueError("OpenSSL operation failed")
    return result.stdout


def _public_der(path):
    der = _openssl(["pkey", "-pubin", "-in", str(path), "-outform", "DER"])
    if len(der) != 44 or not der.startswith(ED25519_PREFIX):
        raise ValueError("expected Ed25519 public key")
    return der


def fingerprint(path):
    return hashlib.sha256(_public_der(path)).hexdigest()


def _message(body):
    if not isinstance(body, dict):
        raise ValueError("expected statement object")
    return b"PHI369/chronos-beacon/v1\x00" + json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sign_statement(private_key, body):
    """Operator-only signing; keys are never embedded in artifacts."""
    with tempfile.TemporaryDirectory() as tmp:
        msg = Path(tmp) / "message"
        msg.write_bytes(_message(body))
        signature = _openssl(["pkeyutl", "-sign", "-inkey", str(private_key),
                              "-rawin", "-in", str(msg)])
    if len(signature) != 64:
        raise ValueError("expected Ed25519 signature")
    return {"body": body, "signature": signature.hex()}


def verify_statement(public_key, expected_fingerprint, statement, body):
    _hash(expected_fingerprint)
    _keys(statement, ("body", "signature"))
    if _message(statement["body"]) != _message(body):
        raise ValueError("statement body mismatch")
    sig = statement["signature"]
    if not isinstance(sig, str) or len(sig) != 128:
        raise ValueError("invalid signature")
    try:
        raw = bytes.fromhex(sig)
    except ValueError as exc:
        raise ValueError("invalid signature encoding") from exc
    if len(raw) != 64 or raw.hex() != sig:
        raise ValueError("noncanonical signature")
    # Verify against the same canonical key bytes that were fingerprinted.
    der = _public_der(public_key)
    if hashlib.sha256(der).hexdigest() != expected_fingerprint:
        raise ValueError("public key fingerprint mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        msg, sigfile, keyfile = root / "message", root / "signature", root / "key.der"
        msg.write_bytes(_message(body))
        sigfile.write_bytes(raw)
        keyfile.write_bytes(der)
        _openssl(["pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                  "-inkey", str(keyfile), "-rawin", "-in", str(msg),
                  "-sigfile", str(sigfile)])
    return True


def manifest(family, trial_id, source_id, round_number, witness_key, source_key, source_kind):
    validate_family(family)
    specs = {r["trial_id"]: r for r in family["trials"]}
    if not isinstance(trial_id, str) or trial_id not in specs:
        raise ValueError("trial not registered")
    if not isinstance(source_id, str) or ID.fullmatch(source_id) is None:
        raise ValueError("invalid source ID")
    if type(round_number) is not int or not 1 <= round_number <= 2**63-1:
        raise ValueError("invalid pulse round")
    _hash(witness_key)
    _hash(source_key)
    if witness_key == source_key:
        raise ValueError("witness and source must have distinct keys")
    if source_kind not in KINDS:
        raise ValueError("unknown source kind")
    return {"scope": SCOPE, "family_digest": _digest(family),
            "trial_id": trial_id, "count": specs[trial_id]["count"],
            "source_id": source_id, "round": round_number,
            "witness_key": witness_key, "source_key": source_key,
            "source_kind": source_kind, "expansion": "shake256_msb_v1"}


def validate_manifest(family, m):
    _keys(m, ("scope", "family_digest", "trial_id", "count", "source_id",
              "round", "witness_key", "source_key", "source_kind", "expansion"))
    expected = manifest(family, m["trial_id"], m["source_id"], m["round"],
                        m["witness_key"], m["source_key"], m["source_kind"])
    if _digest(m) != _digest(expected):
        raise ValueError("manifest mismatch")


def plan_body(m):
    return {"scope": SCOPE, "kind": "plan", "manifest_digest": _digest(m)}


def forecast_body(m, frozen):
    validate_forecast(plan(m["trial_id"], m["count"]), frozen)
    return {"scope": SCOPE, "kind": "forecast", "manifest_digest": _digest(m),
            "forecast_digest": _digest(frozen)}


def pulse_body(m, entropy):
    _hash(entropy)
    # Provider statement independent of predictor, family and manifest.
    return {"scope": SCOPE, "kind": "pulse", "source_id": m["source_id"],
            "round": m["round"], "entropy": entropy}


def outcomes(m, entropy):
    _hash(entropy)
    # Forecast is intentionally excluded: outcome cannot depend on predictions.
    seed = b"PHI369/chronos-beacon/outcomes/v1\x00" + bytes.fromhex(_digest(m)) + bytes.fromhex(entropy)
    raw = hashlib.shake_256(seed).digest((m["count"] + 7)//8)
    return [(raw[i//8] >> (7-i%8)) & 1 for i in range(m["count"])]


def closure_body(m, frozen, pulse, bits):
    return {"scope": SCOPE, "kind": "closure", "manifest_digest": _digest(m),
            "forecast_digest": _digest(frozen), "pulse_digest": _digest(pulse),
            "outcome_digest": _digest(bits)}


def audit(family, family_pin, m, manifest_pin, packet, witness_public, source_public):
    _hash(family_pin)
    _hash(manifest_pin)
    validate_manifest(family, m)
    if _digest(family) != family_pin or _digest(m) != manifest_pin:
        raise ValueError("independently retained pin mismatch")
    _keys(packet, ("plan", "forecast", "forecast_receipt", "pulse", "closure"))
    frozen = packet["forecast"]
    verify_statement(witness_public, m["witness_key"], packet["plan"], plan_body(m))
    verify_statement(witness_public, m["witness_key"], packet["forecast_receipt"],
                     forecast_body(m, frozen))
    _keys(packet["pulse"], ("body", "signature"))
    _keys(packet["pulse"]["body"], ("scope", "kind", "source_id", "round", "entropy"))
    entropy = packet["pulse"]["body"]["entropy"]
    verify_statement(source_public, m["source_key"], packet["pulse"], pulse_body(m, entropy))
    bits = outcomes(m, entropy)
    verify_statement(witness_public, m["witness_key"], packet["closure"],
                     closure_body(m, frozen, packet["pulse"], bits))
    result = score(plan(m["trial_id"], m["count"]), frozen, bits)
    numerator, denominator = int(result["p_value_numerator"]), int(result["p_value_denominator"])
    members = len(family["trials"])
    return {**result, "scope": SCOPE, "trial_id": m["trial_id"],
            "source_kind": m["source_kind"], "signatures_valid": True,
            "pinned_keys_distinct": True, "pulse_round_matches": True,
            "family_pin_matches": True, "manifest_pin_matches": True,
            "outcome_derivation_matches": True, "outcomes": bits,
            "conditional_bonferroni_pass": numerator*100*members <= denominator,
            "confirmatory_status": "held",
            "witness_identity_verified": False, "source_identity_verified": False,
            "external_publication_verified": False, "entropy_independence_verified": False,
            "timing_verified": False, "blindness_verified": False,
            "trial_family_completeness_verified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fingerprint")
    p.add_argument("key")
    s = sub.add_parser("sign")
    for arg in ("key", "body", "output"):
        s.add_argument(arg)
    a = sub.add_parser("audit")
    for arg in ("family", "family_pin", "manifest", "manifest_pin", "packet",
                "witness_public", "source_public"):
        a.add_argument(arg)
    args = parser.parse_args(argv)
    if args.cmd == "fingerprint":
        print(fingerprint(args.key))
    elif args.cmd == "sign":
        write_new(args.output, sign_statement(args.key, read_json(args.body)))
    else:
        print(json.dumps(audit(read_json(args.family), args.family_pin,
                               read_json(args.manifest), args.manifest_pin,
                               read_json(args.packet), args.witness_public,
                               args.source_public), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

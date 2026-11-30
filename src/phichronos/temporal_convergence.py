"""Temporal Convergence: bounded causal control and unapproved evidence handoff."""
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path

from .chronos_witness import audit
from .prediction_observatory import _digest, _keys
from .temporal_blind import read_json, write_new

GENESIS_REV = "e5996fd680ad39f051f31659a20f8d546f1c0991"
GENESIS_BLOB = "6c34162b9f8488741324629adb2fbea3e5e8d284"
MEMORY_REV = "d6e5ab1bead458d9af37636d2e81782bf4314276"
SCOPE = "temporal_convergence_r08"


def load_genesis(root):
    """Execute only the exact reviewed upstream experiment bytes."""
    path = Path(root) / "experiments" / "phi_genesis_002.py"
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()
    if blob != GENESIS_BLOB:
        raise ValueError("PhiGenesis experiment source differs from reviewed blob")
    # Compile the checked bytes, not a second read or a cached pyc.
    import types
    module = types.ModuleType("pinned_genesis_002")
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def causal_forecast(root, request):
    """Native abstraction of fully observed deterministic transitions only."""
    _keys(request, ("outputs", "transitions", "queries"))
    outputs, transitions, queries = (request[k] for k in ("outputs", "transitions", "queries"))
    if not isinstance(outputs, list) or not 1 <= len(outputs) <= 256:
        raise ValueError("expected 1 to 256 observed states")
    n = len(outputs)
    if any(type(x) is not int or x not in (0, 1) for x in outputs):
        raise ValueError("expected binary observed outputs")
    if not isinstance(transitions, list) or len(transitions) != n:
        raise ValueError("incomplete transition observations")
    if not isinstance(transitions[0], list) or not 1 <= len(transitions[0]) <= 16:
        raise ValueError("expected 1 to 16 actions")
    actions = len(transitions[0])
    for row in transitions:
        if not isinstance(row, list) or len(row) != actions or any(
                type(x) is not int or not 0 <= x < n for x in row):
            raise ValueError("invalid observed transition")
    if not isinstance(queries, list) or not 1 <= len(queries) <= 1000:
        raise ValueError("expected 1 to 1000 queries")
    for q in queries:
        _keys(q, ("start", "actions"))
        if type(q["start"]) is not int or not 0 <= q["start"] < n:
            raise ValueError("invalid start state")
        if not isinstance(q["actions"], list) or len(q["actions"]) > 256 or any(
                type(a) is not int or not 0 <= a < actions for a in q["actions"]):
            raise ValueError("invalid action sequence")
    native = load_genesis(root)
    np = native.np
    labels = [int(x) for x in native.refine(np.array(outputs), np.array(transitions))]
    if len(labels) != n:
        raise ValueError("invalid native partition")
    reduced = {}
    for i, label in enumerate(labels):
        signature = (outputs[i], tuple(labels[j] for j in transitions[i]))
        if label in reduced and reduced[label] != signature:
            raise ValueError("native partition does not preserve observations")
        reduced[label] = signature
    predictions = []
    for q in queries:
        label = labels[q["start"]]
        for action in q["actions"]:
            label = reduced[label][1][action]
        predictions.append(reduced[label][0])
    return {"scope": SCOPE, "mode": "observed_deterministic_causal_control",
            "genesis_reviewed_revision": GENESIS_REV, "genesis_blob": GENESIS_BLOB,
            "request_digest": _digest(request), "observed_states": n,
            "abstract_states": len(reduced), "predictions": predictions,
            "authority": "NONE", "random_future_prediction": False}


def memory_draft(family, family_pin, exports, pins, blob_id):
    """Recompute R0.6 audit; export an inert summary, never apply a mutation."""
    if not isinstance(blob_id, str) or re.fullmatch(r"[0-9a-f]{32}", blob_id) is None:
        raise ValueError("explicit target blob ID required")
    result = audit(family, family_pin, exports, pins)
    source_digest = _digest({"family": family, "family_pin": family_pin,
                             "exports": exports, "pins": pins})
    summary = {"scope": SCOPE, "classification": "conditional_derived_unverified",
               "family_digest": family_pin, "audit_digest": _digest(result),
               "source_bundle_digest": source_digest, "planned": result["planned"],
               "counts": result["counts"],
               "declared_family_complete": result["declared_family_complete"],
               "conditional_corrected_rejection": result["any_corrected_rejection"],
               "confirmatory_status": "held",
               "timing_verified": False, "blindness_verified": False,
               "entropy_independence_verified": False,
               "trial_family_completeness_verified": False,
               "witness_identity_verified": False,
               "authority": "NONE", "retrocausality_established": False,
               "memory_upstream_revision": MEMORY_REV}
    content = json.dumps(summary, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"schema": "phi-memory9/operator-plan-r0.4", "action": "enter",
            "reason": "Operator review required: conditional PhiChronos audit summary only",
            "blob_id": blob_id, "content": content,
            "source_ref": "urn:sha256:" + source_digest}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("causal")
    for name in ("genesis_root", "request", "output"):
        c.add_argument(name)
    m = sub.add_parser("memory-draft")
    for name in ("family", "family_pin", "exports", "pins", "blob_id", "output"):
        m.add_argument(name)
    args = parser.parse_args(argv)
    if args.cmd == "causal":
        result = causal_forecast(args.genesis_root, read_json(args.request))
    else:
        result = memory_draft(read_json(args.family), args.family_pin,
                              read_json(args.exports), read_json(args.pins), args.blob_id)
    write_new(args.output, result, private=True)


if __name__ == "__main__":
    main()

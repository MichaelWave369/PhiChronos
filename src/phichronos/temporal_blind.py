"""Temporal Blind: separate role interfaces and a durable witness journal.

Local integrity and ordering under a trusted witness, not independent time proof.
"""
import argparse
import json
import secrets
import sqlite3
from pathlib import Path

from .prediction_observatory import (
    _digest, _hash, _keys, _manifest, evaluate, register, seal,
)

STAGES = ("manifest", "forecast", "reveal")
GENESIS = "0" * 64
SCOPE = "temporal_blind_v1"


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("nonfinite JSON constant: " + value)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_unique, parse_constant=_invalid_constant)


def write_new(path, value, private=False):
    # Exclusive creation prevents overwriting existing receipts.
    # POSIX mode limits access to the owner, but Windows ACLs need separate setup.
    import os
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def keeper(count):
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError("event count must be 1 to 10000")
    outcomes = {f"e{i:05d}": secrets.randbits(1) for i in range(count)}
    return seal(outcomes)


def receipt(stage, session, payload_digest, previous):
    if stage not in STAGES:
        raise ValueError("invalid stage")
    for value in (session, payload_digest, previous):
        _hash(value)
    body = {"scope": SCOPE, "stage": stage, "session": session,
            "payload_digest": payload_digest, "previous": previous}
    return {**body, "digest": _digest(body)}


def verify_chain(public, frozen, reveal, receipts, pinned_forecast):
    """Require a forecast digest retained before reveal by an external party."""
    _hash(pinned_forecast)
    result = evaluate(public, frozen, reveal)
    if not isinstance(receipts, list) or len(receipts) != 3:
        raise ValueError("expected three receipts")
    session = _digest(public)
    previous = GENESIS
    for stage, payload, supplied in zip(STAGES, (public, frozen, reveal), receipts):
        expected = receipt(stage, session, _digest(payload), previous)
        if supplied != expected:
            raise ValueError("witness chain mismatch")
        previous = expected["digest"]
        if stage == "forecast" and previous != pinned_forecast:
            raise ValueError("independently pinned forecast mismatch")
    return {**result, "witness_chain_valid": True, "forecast_pin_matches": True,
            "witness_independence_verified": False,
            "timing_verified": False, "blindness_verified": False}


class Witness:
    """Single-session stage journal keyed by the manifest digest.

    SQLite transaction serializes writers; no update/delete exposed by API.
    A database owner can still rewrite the database.
    """

    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA busy_timeout = 5000")
        self.db.execute("""CREATE TABLE IF NOT EXISTS journal (
            session TEXT NOT NULL, seq INTEGER NOT NULL,
            payload TEXT NOT NULL, entry TEXT NOT NULL,
            PRIMARY KEY (session, seq))""")

    def close(self):
        self.db.close()

    def _rows(self, session):
        rows = self.db.execute(
            "SELECT seq, payload, entry FROM journal WHERE session=? ORDER BY seq",
            (session,)).fetchall()
        result = []
        previous = GENESIS
        for index, (seq, payload, entry) in enumerate(rows):
            if seq != index or index >= len(STAGES):
                raise ValueError("journal sequence corrupt")
            value, actual = json.loads(payload), json.loads(entry)
            expected = receipt(STAGES[index], session, _digest(value), previous)
            if actual != expected:
                raise ValueError("journal integrity failure")
            previous = actual["digest"]
            result.append((value, actual))
        return result

    def append(self, stage, public, payload, pinned_forecast=None):
        _manifest(public)
        session = _digest(public)
        if stage not in STAGES:
            raise ValueError("invalid stage")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            rows = self._rows(session)
            index = len(rows)
            if index >= len(STAGES) or STAGES[index] != stage:
                raise ValueError("duplicate or out-of-order stage")
            if index == 0:
                if payload != public:
                    raise ValueError("manifest mismatch")
            elif rows[0][0] != public:
                raise ValueError("stored manifest mismatch")
            if stage == "forecast":
                _keys(payload, ("scope", "manifest_digest", "probabilities", "receipt"))
                if register(public, payload["probabilities"]) != payload:
                    raise ValueError("invalid forecast")
            if stage == "reveal":
                _hash(pinned_forecast)
                if rows[1][1]["digest"] != pinned_forecast:
                    raise ValueError("forecast pin mismatch")
                evaluate(public, rows[1][0], payload)
            previous = rows[-1][1]["digest"] if rows else GENESIS
            entry = receipt(stage, session, _digest(payload), previous)
            self.db.execute("INSERT INTO journal VALUES (?, ?, ?, ?)",
                            (session, index, json.dumps(payload, allow_nan=False),
                             json.dumps(entry, allow_nan=False)))
            self.db.execute("COMMIT")
            return entry
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def receipts(self, public):
        _manifest(public)
        return [entry for _, entry in self._rows(_digest(public))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keeper")
    k.add_argument("count", type=int)
    k.add_argument("public")
    k.add_argument("private")
    f = sub.add_parser("predict")
    f.add_argument("public")
    f.add_argument("probabilities")
    f.add_argument("output")
    w = sub.add_parser("witness")
    w.add_argument("db")
    w.add_argument("stage", choices=STAGES)
    w.add_argument("public")
    w.add_argument("payload")
    w.add_argument("output")
    w.add_argument("--forecast-pin")
    x = sub.add_parser("export")
    x.add_argument("db")
    x.add_argument("public")
    x.add_argument("stage", choices=STAGES)
    x.add_argument("output")
    a = sub.add_parser("audit")
    for field in ("public", "forecast", "reveal", "manifest_receipt",
                  "forecast_receipt", "reveal_receipt", "forecast_pin"):
        a.add_argument(field)
    args = parser.parse_args(argv)
    if args.cmd == "keeper":
        if Path(args.public).resolve() == Path(args.private).resolve():
            raise ValueError("public and private paths must differ")
        public, reveal = keeper(args.count)
        write_new(args.private, reveal, private=True)
        write_new(args.public, public)
    elif args.cmd == "predict":
        write_new(args.output, register(read_json(args.public),
                                        read_json(args.probabilities)))
    elif args.cmd == "witness":
        # A committed journal entry survives even if receipt file creation fails.
        # Retrieve with the separate export command/API; do not re-append.
        witness = Witness(args.db)
        try:
            entry = witness.append(args.stage, read_json(args.public),
                                   read_json(args.payload), args.forecast_pin)
            write_new(args.output, entry)
        finally:
            witness.close()
    elif args.cmd == "export":
        witness = Witness(args.db)
        try:
            entries = witness.receipts(read_json(args.public))
            index = STAGES.index(args.stage)
            if index >= len(entries):
                raise ValueError("stage not yet committed")
            write_new(args.output, entries[index])
        finally:
            witness.close()
    else:
        result = verify_chain(read_json(args.public), read_json(args.forecast),
                              read_json(args.reveal),
                              [read_json(args.manifest_receipt),
                               read_json(args.forecast_receipt),
                               read_json(args.reveal_receipt)], args.forecast_pin)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

"""Validate operator-authored historical provenance, not historical truth."""
import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlsplit

KINDS = {"archive_catalog", "published_account", "participant_account", "primary_record"}
STATUSES = {"documented", "reported", "unverified", "hypothesis"}


def _string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected nonempty string")
    return value


def _date(value):
    if not isinstance(value, str):
        raise ValueError("expected ISO calendar date")
    result = dt.date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return result


def _span(start, end):
    if start is None and end is None:
        return None
    a, b = _date(start), _date(end)
    if a > b:
        raise ValueError("reversed date interval")
    return a, b


def _index(rows):
    if not isinstance(rows, list):
        raise ValueError("expected list")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected object")
        key = _string(row.get("id"))
        if key in result:
            raise ValueError("duplicate ID: " + key)
        result[key] = row
    return result


def audit(ledger):
    """Return deterministic classifications; dates are not causal links."""
    if type(ledger.get("schema")) is not int or ledger["schema"] != 1:
        raise ValueError("unsupported schema")
    window = ledger["reference_window"]
    _string(window["basis"])
    reference = _span(window["start"], window["end"])
    if reference is None:
        raise ValueError("reference window required")
    sources = _index(ledger["sources"])
    claims = _index(ledger["claims"])
    if not sources or not claims:
        raise ValueError("empty ledger")
    for row in sources.values():
        if row["kind"] not in KINDS:
            raise ValueError("unknown source kind")
        url = urlsplit(_string(row["url"]))
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("expected public HTTPS source")
        for field in ("locator", "group", "limit"):
            _string(row[field])
    records = []
    for key, row in sorted(claims.items()):
        for field in ("claim", "limit"):
            _string(row[field])
        status = row["status"]
        if status not in STATUSES:
            raise ValueError("unknown claim status")
        span = _span(row["start"], row["end"])
        refs = row["sources"]
        if not isinstance(refs, list) or any(not isinstance(r, str) for r in refs):
            raise ValueError("source references must be strings")
        if len(refs) != len(set(refs)) or any(r not in sources for r in refs):
            raise ValueError("duplicate or dangling source reference")
        if status in {"documented", "reported"} and not refs:
            raise ValueError("supported claim requires a source")
        if status == "documented" and not any(sources[r]["kind"] == "primary_record" for r in refs):
            raise ValueError("documented claim requires a primary record")
        chronology = "UNKNOWN"
        if span is not None:
            if span[1] < reference[0]:
                chronology = "PRE-NINE"
            elif span[0] > reference[1]:
                chronology = "POST-NINE"
            else:
                chronology = "OVERLAP"
        records.append({"id": key, "status": status, "chronology": chronology,
                        "source_groups": sorted({sources[r]["group"] for r in refs}),
                        "limit": row["limit"]})
    return {"schema": 1, "records": records,
            "scope": "Operator-declared metadata validation only; no truth or causation inference."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(json.loads(args.ledger.read_text(encoding="utf-8"))), indent=2))


if __name__ == "__main__":
    main()

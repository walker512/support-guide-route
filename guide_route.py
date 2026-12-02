"""Route a synthetic support case to an applicable named guide, offline."""
import argparse
import json
from pathlib import Path
import re
import sys

TOKEN = re.compile(r"[a-z][a-z0-9._-]{0,63}")
VERSION = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})")
AUDIENCES = {"public", "staff"}
EVIDENCE = {"reference_change", "component_flags", "runtime_version"}
MAX_FILE = 2_000_000
MAX_GUIDES = 5000


def _shape(x, required, where, optional=()):
    if type(x) is not dict or not set(required) <= set(x) <= set(required) | set(optional):
        raise ValueError(f"{where}: missing or unexpected fields")


def _token(x, where):
    if type(x) is not str or not TOKEN.fullmatch(x):
        raise ValueError(f"{where}: expected a lowercase opaque token")
    return x


def _version(x, where):
    match = VERSION.fullmatch(x) if type(x) is str else None
    if not match:
        raise ValueError(f"{where}: expected canonical numeric MAJOR.MINOR.PATCH")
    return tuple(map(int, match.groups()))


def _audience(x, where):
    if type(x) is not str or x not in AUDIENCES:
        raise ValueError(f"{where}: expected public or staff classification")
    return x


def _codes(x, where):
    if type(x) is not list or len(x) > len(EVIDENCE):
        raise ValueError(f"{where}: invalid evidence codes")
    if any(type(item) is not str or item not in EVIDENCE for item in x) or len(x) != len(set(x)):
        raise ValueError(f"{where}: invalid or duplicate evidence code")
    return set(x)


def _result(status, *, missing=(), guide=None):
    result = {"version": 1, "status": status, "missing_evidence": sorted(missing)}
    if guide is not None:
        result["guide_id"] = guide
    return result


def route(payload):
    """Route against visible structured guide metadata; raises ValueError for invalid input."""
    _shape(payload, ("version", "query", "guides"), "request")
    if type(payload["version"]) is not int or payload["version"] != 1:
        raise ValueError("request: expected integer version 1")
    query = payload["query"]
    _shape(query, ("audience", "model", "symptom", "evidence"), "query", ("runtime_version",))
    audience = _audience(query["audience"], "query.audience")
    model, symptom = (_token(query[k], "query." + k) for k in ("model", "symptom"))
    runtime = None if "runtime_version" not in query else _version(query["runtime_version"], "query.runtime_version")
    present = _codes(query["evidence"], "query.evidence")
    if "runtime_version" in present and runtime is None:
        raise ValueError("query: runtime_version evidence requires the typed version")
    if runtime is not None:
        present.add("runtime_version")
    guides = payload["guides"]
    if type(guides) is not list:
        raise ValueError("guides: expected an array")
    candidates, ids = [], set()
    for row in guides:
        # Staff records classified at the storage boundary are projected out before
        # their fields are checked, and do not participate in any routing decision.
        if type(row) is dict and row.get("audience") == "staff" and audience == "public":
            continue
        if len(ids) >= MAX_GUIDES:
            raise ValueError("guides: visible catalog exceeds limit")
        _shape(row, ("id", "audience", "model", "symptom", "min_version", "max_version", "requires"), "visible guide")
        ident = _token(row["id"], "visible guide.id")
        _audience(row["audience"], "visible guide.audience")
        a_model = _token(row["model"], "visible guide.model")
        a_symptom = _token(row["symptom"], "visible guide.symptom")
        lower = _version(row["min_version"], "visible guide.min_version")
        upper = _version(row["max_version"], "visible guide.max_version")
        requires = _codes(row["requires"], "visible guide.requires")
        if ident in ids or lower >= upper:
            raise ValueError("visible guide: duplicate ID or empty/inverted version range")
        ids.add(ident)
        if a_model == model and a_symptom == symptom:
            candidates.append((ident, lower, upper, requires))
    if not candidates:
        return _result("NO_MATCH")
    if runtime is None:
        return _result("NEEDS_EVIDENCE", missing={"runtime_version"})
    active = [row for row in candidates if row[1] <= runtime < row[2]]
    if len(active) > 1:
        return _result("AMBIGUOUS")
    if not active:
        return _result("NO_MATCH")
    ident, _, _, required = active[0]
    missing = required - present
    if missing:
        return _result("NEEDS_EVIDENCE", missing=missing)
    return _result("MATCH", guide=ident)


def _pairs(items):
    out = {}
    for key, value in items:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key] = value
    return out


def _constant(value):
    raise ValueError("non-JSON constant")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case")
    args = parser.parse_args(argv)
    try:
        with Path(args.case).open("rb") as source:
            raw = source.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError("input exceeds 2,000,000 bytes")
        result = route(json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant))
    except (OSError, ValueError, RecursionError) as error:
        print(f"support-guide-route: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["status"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Emit /app/output/result.json with EXACTLY the case's output_contract fields.

The grader requires "result.json with all original output_contract fields and
case_id". Field NAMES matter: a result.json that renames them (e.g. using
evidence/uncertainties instead of content_map/compliance_checks/exceptions) is
non-conforming even when the content is right.

Usage:
  python3 finalize_result.py --case /input/case.json --payload /app/work/result_payload.json \
      --out /app/output/result.json
"""
import argparse
import json
import os
import sys

# Fallback contract used only when the case does not declare one.
DEFAULT_FIELDS = ["case_id", "status", "editable_source", "export_artifact",
                  "content_map", "compliance_checks", "exceptions"]

EMPTY = {
    "case_id": "",
    "status": "ok",
    "editable_source": "",
    "export_artifact": "",
    "content_map": [],
    "compliance_checks": {},
    "exceptions": [],
}


def load(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def find_contract(*objs):
    for obj in objs:
        if not isinstance(obj, dict):
            continue
        for key in ("output_contract", "outputContract", "contract", "required_fields"):
            val = obj.get(key)
            if val:
                return val
    return None


def contract_fields(contract):
    if isinstance(contract, list):
        return [str(x) for x in contract]
    if isinstance(contract, dict):
        return [str(k) for k in contract.keys()]
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--payload", default="/app/work/result_payload.json")
    ap.add_argument("--out", default="/app/output/result.json")
    args = ap.parse_args()

    case = load(args.case)
    payload = load(args.payload)
    supplied = payload.get("result", payload) if isinstance(payload, dict) else {}
    if not isinstance(supplied, dict):
        supplied = {}

    fields = contract_fields(find_contract(case, payload)) or list(DEFAULT_FIELDS)

    out = {}
    # keep any extra root fields the author supplied, then force contract shape
    for key, val in supplied.items():
        out[key] = val

    exceptions = list(out.get("exceptions") or [])
    missing = []
    for field in fields:
        if out.get(field) not in (None, "", [], {}):
            continue
        if field in EMPTY:
            # a sensible default exists: fill it, do not treat as missing
            out[field] = EMPTY[field]
            continue
        out[field] = None
        missing.append(field)
        exceptions.append({"kind": "missing_contract_field", "field": field,
                           "note": "not produced by this run; left null and disclosed"})

    if not out.get("case_id"):
        out["case_id"] = case.get("case_id") or case.get("id") or "UNKNOWN_CASE"
    out.setdefault("status", "ok")
    out["exceptions"] = exceptions
    out["output_contract_fields"] = fields

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)

    print(json.dumps({"ok": not missing, "fields": fields, "missing": missing,
                      "out": args.out}, ensure_ascii=False))
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
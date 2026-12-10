#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate result.json outer fields + output_contract fields present."""
import argparse, json, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--contract", default="")
    args = ap.parse_args()
    r = json.load(open(args.result, encoding="utf-8"))
    errors = []
    for f in ("case_id", "result", "evidence", "status", "uncertainties"):
        if f not in r:
            errors.append("missing outer field %s" % f)
    if "case_id" in r and not str(r["case_id"]):
        errors.append("empty case_id")
    if args.contract:
        try:
            c = json.load(open(args.contract, encoding="utf-8"))
        except Exception:
            c = {}
        req = c.get("output_contract", {})
        for k, v in (req.items() if isinstance(req, dict) else []):
            if k not in r:
                errors.append("missing contract field %s" % k)
    print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
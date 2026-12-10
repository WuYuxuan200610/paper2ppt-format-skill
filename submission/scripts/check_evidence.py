#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Page-level evidence checks: numbers/units preserved, figure refs valid,
bullets within limits, notes non-redundant, schematic marked."""
import argparse, json, os, re, sys


def norm(t):
    return re.sub(r"\s+", " ", (t or "")).strip()


def ngrams(t, n=3):
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "", t.lower())
    return {t[i:i + n] for i in range(len(t) - n + 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outline", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--check", required=True)
    ap.add_argument("--orig-text", default="")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    outline = json.load(open(args.outline, encoding="utf-8"))
    ctx = json.load(open(args.pages, encoding="utf-8"))
    pages = ctx.get("pages", [])
    cfg = ctx.get("style", {})
    bullets_max = cfg.get("bullets_max", 4)
    bullet_words = cfg.get("bullet_words_max", 15)
    overlap_max = cfg.get("notes_overlap_max", 0.40)

    orig = open(args.orig_text, encoding="utf-8", errors="replace").read() if args.orig_text else (outline.get("source_text") or "")

    checks = []
    def add(cid, ok, detail):
        checks.append({"id": cid, "pass": bool(ok), "detail": detail})

    # figure refs valid and cited figures exist
    cited = []
    for p in pages:
        for ev in p.get("evidence", []):
            m = re.match(r"Fig(?:ure)?\.?\s*(\d+)", ev.get("ref", ""))
            if m:
                cited.append(int(m.group(1)))
            if ev.get("type") == "figure" and not re.match(r"Fig", ev.get("ref", "")):
                add("fig_ref_missing", False, "page %s figure evidence without Fig ref" % p["page"])
    known = set(int(x) for x in re.findall(r"Fig(?:ure)?\.?\s*(\d+)", orig))
    missing = [c for c in cited if known and c not in known]
    add("fig_refs_valid", not (known and missing), "missing refs: %s" % missing if missing else "ok")

    holds = []
    for p in pages:
        # bullets count and words
        bl = p.get("bullets", [])
        if len(bl) > bullets_max:
            holds.append("page %s has %d bullets (>%d)" % (p["page"], len(bl), bullets_max))
        for b in bl:
            if len(b.split()) > bullet_words:
                holds.append("page %s bullet too long: %r" % (p["page"], b[:60]))
        # schematic not presented as data
        for ev in p.get("evidence", []):
            if ev.get("type") == "figure":
                if ev.get("schematic") and ev.get("claimed_as_data"):
                    holds.append("page %s: schematic claimed as data" % p["page"])
        # notes non-empty and not too overlapping with bullets/claim
        notes = p.get("notes", "")
        claim = norm(p.get("claim", ""))
        body = " ".join(bl)
        if not notes.strip():
            holds.append("page %s: notes empty" % p["page"])
        else:
            ov = len(ngrams(body + " " + claim) & ngrams(notes)) / max(1, len(ngrams(body + " " + claim)))
            if ov > overlap_max:
                holds.append("page %s: notes overlap page text %.0f%%" % (p["page"], ov * 100))
    add("page_limits_and_notes", not holds, "; ".join(holds) if holds else "ok")

    # values on pages should appear in original text
    lost = []
    for p in pages:
        for ev in p.get("evidence", []):
            for v in ev.get("values", []):
                core = re.sub(r"\s+", "", str(v))
                if core and orig and core not in re.sub(r"\s+", "", orig) and not ev.get("schematic"):
                    lost.append("page %s value %r not located in original" % (p["page"], v))
    add("values_preserved", not lost, "; ".join(lost[:8]) if lost else "ok")

    ok = all(c["pass"] for c in checks)
    json.dump({"ok": ok, "checks": checks}, open(args.check, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for c in checks:
        print("[%s] %-18s %s" % ("ok" if c["pass"] else "FAIL", c["id"], c["detail"]))
    return 1 if (args.strict and not ok) else 0


if __name__ == "__main__":
    raise SystemExit(main())
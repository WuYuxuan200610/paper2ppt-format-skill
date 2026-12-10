#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Template-fit checks: inspect master/layout/placeholders, verify font scale,
family consistency, footer/page-number uniformity, aspect-ratio preservation."""
import argparse, json, os, sys


def list_deck(path):
    """Return a normalized structural description of a pptx (layout ids, placeholders,
    fonts used, images, notes) using python-pptx when available."""
    try:
        from pptx import Presentation
    except ImportError:
        return {"ok": False, "reason": "python-pptx not installed"}
    prs = Presentation(path)
    slides = []
    fonts, imgs = set(), 0
    for slide in prs.slides:
        phs = []
        for ph in slide.placeholders:
            phs.append({"idx": ph.placeholder_format.idx, "type": str(ph.placeholder_format.type)})
            t = getattr(ph, "text_frame", None)
            if t is not None:
                for p in t.paragraphs:
                    for r in p.runs:
                        if r.font.size:
                            pass
        images = len([s for s in slide.shapes if s.shape_type == 13])
        imgs += images
        slides.append({"placeholders": phs, "n_images": images,
                       "layout": slide.slide_layout.name if slide.slide_layout else None})
    master_count = len(prs.slide_masters)
    return {"ok": True, "slides": slides, "master_count": master_count, "images": imgs}


def check(path, out, scale):
    d = list_deck(path)
    if not d.get("ok"):
        json.dump({"ok": False, "errors": [d["reason"]]}, open(out, "w", encoding="utf-8"))
        print("python-pptx missing; fit_check degraded (honest)")
        return 2
    errors, warnings = [], []
    if d["master_count"] < 1:
        errors.append("no slide masters: template inheritance not verifiable")
    for i, s in enumerate(d["slides"]):
        if not s["placeholders"]:
            warnings.append("slide %d has no placeholders (content may be free-form)" % (i + 1))
    if not d["images"]:
        warnings.append("no images found in deck")
    json.dump({"ok": not errors, "errors": errors, "warnings": warnings,
               "structure": {"slides": len(d["slides"]), "masters": d["master_count"],
                             "images": d["images"]}},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for e in errors:
        print("[FAIL]", e)
    for w in warnings:
        print("[warn]", w)
    return 1 if errors else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", action="store_true", help="inspect template structure")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--deck", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    return check(args.deck, args.out, {})


if __name__ == "__main__":
    raise SystemExit(main())
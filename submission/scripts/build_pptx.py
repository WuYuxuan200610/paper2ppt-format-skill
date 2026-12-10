#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the editable deck from pages.json + outline; python-pptx if available."""
import argparse, json, os, sys


def build(pptx_path, style, pages):
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        with open(pptx_path + ".unavailable", "w") as f:
            f.write("python-pptx not installed; build skipped (honest degraded state)")
        return {"built": False, "reason": "python-pptx missing"}
    prs = Presentation()
    blank = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]
    for p in pages:
        slide = prs.slides.add_slide(blank)
        title = slide.shapes.title
        if title is not None:
            title.text = p.get("claim", "")
        body = None
        for ph in slide.placeholders:
            if ph.placeholder_format.idx == 1:
                body = ph
        if body is not None:
            body.text = "\n".join(p.get("bullets", []))
        notes = slide.notes_slide
        notes.notes_text_frame.text = p.get("notes", "")
    prs.save(pptx_path)
    return {"built": True, "slides": len(pages), "path": pptx_path}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ctx = json.load(open(args.pages, encoding="utf-8"))
    res = build(args.out, ctx.get("style", {}), ctx.get("pages", []))
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("built") else 2


if __name__ == "__main__":
    raise SystemExit(main())
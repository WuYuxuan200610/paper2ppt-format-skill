#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract real figures/tables from the paper into work/figures/.

Two independent paths, because papers differ:
  1. caption-anchored rendering: locate "Fig. N"/"Table N" caption text and
     render the region above it (where the artwork usually sits);
  2. embedded raster images: pull every image object out of the pages.
Deterministic (sorted), non-destructive, and honest: anything not found is
recorded as an exception instead of being replaced by an invented graphic.
"""
import argparse
import json
import os
import re
import sys


def _safe(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)


def extract(pdf_path, outdir, dpi=150, max_figures=12):
    manifest = {"source": pdf_path, "figures": [], "exceptions": [],
                "scanned_like": False, "pages": 0}
    try:
        import pymupdf  # type: ignore
    except ImportError:
        manifest["exceptions"].append({"kind": "no_pdf_engine",
                                       "detail": "pymupdf missing; cannot extract figures"})
        return manifest
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as exc:  # noqa: BLE001
        manifest["exceptions"].append({"kind": "pdf_open_failed", "detail": str(exc)[:200]})
        return manifest

    if getattr(doc, "needs_pass", False):
        manifest["exceptions"].append({"kind": "pdf_encrypted",
                                       "detail": "password protected; text layer unavailable"})
        return manifest

    manifest["pages"] = doc.page_count
    total_text = 0
    for page in doc:
        try:
            total_text += len(page.get_text() or "")
        except Exception:
            pass
    manifest["scanned_like"] = total_text < 120 * max(1, doc.page_count)
    if manifest["scanned_like"]:
        manifest["exceptions"].append({
            "kind": "pdf_without_text_layer",
            "detail": "very little extractable text; figures may not be locatable "
                      "(scanned document) - reported instead of invented"})

    os.makedirs(outdir, exist_ok=True)
    seen_refs = set()

    # path 1: caption-anchored regions
    for pno, page in enumerate(doc, start=1):
        try:
            text = page.get_text() or ""
        except Exception:
            continue
        for match in re.finditer(r"\b(Fig(?:ure)?\.?\s*(\d+))", text):
            ref = "Fig. %s" % match.group(2)
            if ref in seen_refs or len(seen_refs) >= max_figures:
                continue
            try:
                hits = page.search_for(match.group(1))
            except Exception:
                hits = []
            if not hits:
                continue
            caption = max(hits, key=lambda r: r.y0)
            top = max(30.0, caption.y0 - 320.0)
            clip = pymupdf.Rect(page.rect.x0 + 20, top, page.rect.x1 - 20, caption.y0 - 4)
            if clip.height < 40 or clip.width < 60:
                continue
            try:
                pix = page.get_pixmap(dpi=dpi, clip=clip)
                path = os.path.join(outdir, _safe("p%d_%s.png" % (pno, ref)))
                pix.save(path)
                manifest["figures"].append({"ref": ref, "page": pno, "path": path,
                                            "method": "caption_region",
                                            "width": pix.width, "height": pix.height})
                seen_refs.add(ref)
            except Exception as exc:  # noqa: BLE001
                manifest["exceptions"].append({"kind": "figure_render_failed", "ref": ref,
                                               "page": pno, "detail": str(exc)[:160]})

    # path 2: embedded raster images
    for pno, page in enumerate(doc, start=1):
        try:
            images = page.get_images(full=True)
        except Exception:
            continue
        for order, img in enumerate(sorted(images, key=lambda i: i[0])):
            if len(manifest["figures"]) >= max_figures:
                break
            xref = img[0]
            ref = "Fig_img_p%d_%d" % (pno, order + 1)
            try:
                pix = pymupdf.Pixmap(doc, xref)
                if pix.n - pix.alpha > 3:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                path = os.path.join(outdir, _safe("%s.png" % ref))
                pix.save(path)
                if pix.width < 120 or pix.height < 120:
                    os.remove(path)
                    continue
                manifest["figures"].append({"ref": ref, "page": pno, "path": path,
                                            "method": "embedded_image",
                                            "width": pix.width, "height": pix.height})
            except Exception as exc:  # noqa: BLE001
                manifest["exceptions"].append({"kind": "embedded_image_failed", "page": pno,
                                               "detail": str(exc)[:160]})

    manifest["figures"].sort(key=lambda f: (f["page"], f["ref"]))
    if not manifest["figures"]:
        manifest["exceptions"].append({"kind": "no_figures_extracted",
                                       "detail": "no caption region or embedded image found"})
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--dpi", type=int, default=150)
    args = ap.parse_args()
    man = extract(args.input, args.outdir, dpi=args.dpi)
    os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=2)
    print(json.dumps({"figures": len(man["figures"]), "scanned_like": man["scanned_like"],
                      "exceptions": len(man["exceptions"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
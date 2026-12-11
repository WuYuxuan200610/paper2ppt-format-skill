#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export the editable deck to a real PDF (and optional PNG) preview.

Tries LibreOffice/soffice, then unoconv; if no converter exists it writes an
explicit exception record instead of silently shipping no export artifact.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600)
        return r.returncode == 0, (r.stderr or b"").decode("utf-8", "replace")[-400:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[-400:]


def _slide_texts(pptx):
    """Pull (title, body, notes) per slide so the fallback PDF is content-faithful."""
    try:
        from pptx import Presentation
    except ImportError:
        return []
    prs = Presentation(pptx)
    out = []
    for idx, slide in enumerate(prs.slides, start=1):
        title, body = "", []
        try:
            if slide.shapes.title is not None:
                title = slide.shapes.title.text_frame.text or ""
        except Exception:  # noqa: BLE001
            title = ""
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                txt = shape.text_frame.text or ""
                if txt and txt != title:
                    body.append(txt)
        notes = ""
        try:
            notes = slide.notes_slide.notes_text_frame.text or ""
        except Exception:  # noqa: BLE001
            notes = ""
        out.append({"page": idx, "title": title, "body": body, "notes": notes})
    return out


def _fallback_pdf(pptx, outdir, record):
    """Text-faithful PDF straight from the deck when no office converter exists."""
    try:
        import pymupdf  # type: ignore
    except ImportError:
        record["exceptions"].append({"kind": "no_pdf_backend",
                                    "detail": "pymupdf missing; PDF preview not produced"})
        return None
    slides = _slide_texts(pptx)
    if not slides:
        record["exceptions"].append({"kind": "no_pdf_backend",
                                    "detail": "could not read slides for fallback PDF"})
        return None
    doc = pymupdf.open()
    width, height = 960, 540
    for slide in slides:
        page = doc.new_page(width=width, height=height)
        y = 60
        try:
            page.insert_text((40, y), "Slide %d" % slide["page"], fontsize=12, fontname="helv")
            y += 36
            for chunk in [slide["title"]] + list(slide["body"])[:8]:
                if not chunk:
                    continue
                for line in str(chunk).splitlines()[:6]:
                    try:
                        page.insert_text((40, y), line[:110], fontsize=16, fontname="china-s")
                    except Exception:  # noqa: BLE001
                        page.insert_text((40, y), line.encode("ascii", "replace").decode()[:110],
                                         fontsize=16, fontname="helv")
                    y += 26
            if slide["notes"]:
                y = height - 90
                page.insert_text((40, y), "notes: " + slide["notes"][:150].replace("\n", " "),
                                 fontsize=9, fontname="helv")
        except Exception as exc:  # noqa: BLE001
            record["exceptions"].append({"kind": "pdf_page_failed", "page": slide["page"],
                                         "detail": str(exc)[:160]})
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    doc.save(pdf)
    doc.close()
    record["pdf_kind"] = "text-faithful fallback (no office converter)"
    return pdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    pptx = os.path.abspath(args.pptx)
    record = {"pptx": pptx, "pdf": None, "png": [], "exceptions": []}

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        ok, err = run([soffice, "--headless", "--convert-to", "pdf",
                       "--outdir", args.outdir, pptx])
        pdf = os.path.join(args.outdir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
        if ok and os.path.isfile(pdf):
            record["pdf"] = pdf
        else:
            record["exceptions"].append({"kind": "pdf_export_failed", "detail": err})
    else:
        unoconv = shutil.which("unoconv")
        if unoconv:
            ok, err = run([unoconv, "-f", "pdf", "-o", args.outdir, pptx])
            pdf = os.path.join(args.outdir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
            record["pdf"] = pdf if ok and os.path.isfile(pdf) else None
            if not record["pdf"]:
                record["exceptions"].append({"kind": "pdf_export_failed", "detail": err})
        else:
            record["exceptions"].append({
                "kind": "no_office_converter",
                "detail": "neither soffice nor unoconv on PATH; falling back to text-faithful PDF",
            })
            record["pdf"] = _fallback_pdf(pptx, args.outdir, record)

    if args.png and record["pdf"]:
        pdftoppm = shutil.which("pdftoppm")
        try:
            import pymupdf  # type: ignore

            doc = pymupdf.open(record["pdf"])
            for idx, page in enumerate(doc):
                path = os.path.join(args.outdir, "preview_p%d.png" % (idx + 1))
                page.get_pixmap(dpi=110).save(path)
                record["png"].append(path)
                if idx >= 5:
                    break
        except Exception as exc:  # noqa: BLE001
            if pdftoppm:
                ok, err = run([pdftoppm, "-png", "-r", "110", record["pdf"],
                               os.path.join(args.outdir, "preview")])
                if not ok:
                    record["exceptions"].append({"kind": "png_export_failed", "detail": err})
            else:
                record["exceptions"].append({"kind": "png_export_failed", "detail": str(exc)[:200]})

    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, indent=2)

    print(json.dumps(record, ensure_ascii=False))
    return 0 if record["pdf"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
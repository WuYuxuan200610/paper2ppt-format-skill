#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build (or adapt) the editable deck from pages.json.

Capabilities
- template-aware: builds ON the supplied template, so masters/layouts/theme are
  inherited for real (layout chosen by placeholder semantics, not by name);
- adapt mode: with a supplied starting deck the existing slides are KEPT and only
  the requested target slides are edited in place (never regenerated);
- real figure insertion: extracted figure images are placed with the aspect ratio
  preserved (never stretched, never a placeholder graphic);
- defensive: every failure degrades (template -> default master, picture -> skip
  with a recorded reason) instead of aborting the run.
"""
import argparse
import json
import os

PP_TITLE, PP_CENTER_TITLE, PP_SUBTITLE = 13, 3, 4
PP_BODY, PP_OBJECT, PP_PICTURE = 2, 7, 18

EMU_PER_INCH = 914400


def _ph_info(layout):
    has_title = has_body = has_picture = False
    for ph in layout.placeholders:
        try:
            ptype = int(ph.placeholder_format.type)
        except Exception:
            continue
        if ptype in (PP_TITLE, PP_CENTER_TITLE, PP_SUBTITLE):
            has_title = True
        elif ptype in (PP_BODY, PP_OBJECT):
            has_body = True
        elif ptype == PP_PICTURE:
            has_picture = True
    return has_title, has_body, has_picture


def _pick_layout(prs, kind):
    best, best_score = None, -1e9
    for position, layout in enumerate(prs.slide_layouts):
        has_title, has_body, has_picture = _ph_info(layout)
        if kind == "title":
            score = (3 if has_title else 0) + (1 if has_body else 0)
        elif kind == "section":
            score = (3 if has_title else 0) + (1 if not has_body else 0)
        else:
            score = (2 if has_title else 0) + (4 if has_body else 0) + (1 if has_picture else 0)
        score -= position * 0.001
        if score > best_score:
            best, best_score = layout, score
    return best


def _clear_slides(prs):
    try:
        sld_ids = prs.slides._sldIdLst  # noqa: SLF001
        for sld in list(sld_ids):
            sld_ids.remove(sld)
    except Exception:
        pass


def _set_title(slide, text):
    try:
        if slide.shapes.title is not None:
            slide.shapes.title.text = text
            return True
    except Exception:
        pass
    return False


def _fill_body(slide, bullets, keep_existing=False):
    """Fill the first body-ish placeholder; optional textbox fallback."""
    for ph in slide.placeholders:
        try:
            idx = ph.placeholder_format.idx
            ptype = int(ph.placeholder_format.type)
        except Exception:
            continue
        if ptype in (PP_BODY, PP_OBJECT) or idx in (1, 2):
            try:
                frame = ph.text_frame
                frame.clear()
                for i, bullet in enumerate(bullets[:6]):
                    para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
                    para.text = str(bullet)[:180]
                return "placeholder"
            except Exception:
                continue
    if keep_existing:
        return "kept_no_body_placeholder"
    try:
        from pptx.util import Inches
        box = slide.shapes.add_textbox(Inches(0.8), Inches(1.7), Inches(8.4), Inches(4.6))
        frame = box.text_frame
        frame.word_wrap = True
        for i, bullet in enumerate(bullets[:6]):
            para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            para.text = str(bullet)[:180]
        return "textbox_fallback"
    except Exception:
        return "failed"


def _add_picture_fit(slide, path, left_in, top_in, width_in, height_in):
    """Insert a picture inside the given box, preserving aspect ratio."""
    try:
        from pptx.util import Inches
        from PIL import Image  # type: ignore
        with Image.open(path) as img:
            iw, ih = img.size
    except Exception:
        iw = ih = 0
        try:
            import pymupdf  # type: ignore
            pix = pymupdf.Pixmap(path)
            iw, ih = pix.width, pix.height
        except Exception:
            return None
    if not iw or not ih:
        return None
    box_ratio = width_in / height_in
    img_ratio = iw / ih
    if img_ratio >= box_ratio:
        w = width_in
        h = width_in / img_ratio
    else:
        h = height_in
        w = height_in * img_ratio
    left = left_in + (width_in - w) / 2.0
    top = top_in + (height_in - h) / 2.0
    try:
        from pptx.util import Inches
        return slide.shapes.add_picture(path, Inches(left), Inches(top),
                                        Inches(w), Inches(h))
    except Exception:
        return None


def _notes(slide, text):
    if not text:
        return
    try:
        slide.notes_slide.notes_text_frame.text = text
    except Exception:
        pass


def build(pptx_path, style, pages, template="", mode="generate", starting_deck="",
          target_pages=None):
    try:
        from pptx import Presentation
    except ImportError:
        with open(pptx_path + ".unavailable", "w", encoding="utf-8") as fh:
            fh.write("python-pptx not installed; build skipped (honest degraded state)\n")
        return {"built": False, "reason": "python-pptx missing"}

    adapt = str(mode).lower() in ("edit", "adapt", "adaptation", "modify") and starting_deck \
        and os.path.isfile(starting_deck)
    notes = {"mode": "adapt" if adapt else "generate", "template_inherited": False,
             "pictures_inserted": 0, "pictures_skipped": [], "body_strategies": [],
             "kept_slides": 0, "template_note": ""}

    if adapt:
        try:
            prs = Presentation(starting_deck)
            notes["template_inherited"] = True
            notes["kept_slides"] = len(prs.slides)
        except Exception as exc:  # noqa: BLE001
            notes["template_note"] = "starting_deck_open_failed: %s" % str(exc)[:160]
            adapt = False
            prs = None
    else:
        prs = None

    if prs is None:
        if template and os.path.isfile(template):
            try:
                prs = Presentation(template)
                _clear_slides(prs)
                notes["template_inherited"] = True
            except Exception as exc:  # noqa: BLE001
                notes["template_note"] = "template_open_failed: %s" % str(exc)[:160]
                prs = None
        if prs is None:
            prs = Presentation()
            if not notes["template_note"]:
                notes["template_note"] = "no template supplied"

    targets = set(target_pages or [])
    existing = list(prs.slides)

    for position, page in enumerate(pages):
        index = position + 1
        image_paths = [ev.get("image") for ev in (page.get("evidence") or [])
                       if ev.get("image") and os.path.isfile(ev["image"])]
        bullets = [str(b)[:180] for b in (page.get("bullets") or []) if str(b).strip()]

        if adapt and index <= len(existing) and (not targets or index in targets):
            slide = existing[index - 1]
            _set_title(slide, page.get("claim", ""))
            if bullets:
                notes["body_strategies"].append(_fill_body(slide, bullets, keep_existing=True))
            for path in image_paths[:1]:
                if _add_picture_fit(slide, path, 5.6, 1.6, 3.9, 3.6) is not None:
                    notes["pictures_inserted"] += 1
                else:
                    notes["pictures_skipped"].append({"page": index, "path": path,
                                                      "reason": "adapt_insert_failed"})
            _notes(slide, page.get("notes") or "")
            continue

        kind = page.get("kind") or "content"
        use = kind if (position == 0 and kind in ("title", "section")) else "content"
        layout = _pick_layout(prs, use)
        try:
            slide = prs.slides.add_slide(layout) if layout is not None else prs.slides.add_slide(prs.slide_layouts[0])
        except Exception as exc:  # noqa: BLE001
            slide = prs.slides.add_slide(_pick_layout(prs, "content"))
            notes["template_note"] += "|add_slide_retry:%s" % str(exc)[:60]

        _set_title(slide, page.get("claim", ""))
        if image_paths:
            # text left, figure right (aspect preserved); bullets go to a textbox
            try:
                from pptx.util import Inches
                box = slide.shapes.add_textbox(Inches(0.6), Inches(1.6), Inches(4.6), Inches(4.2))
                frame = box.text_frame
                frame.word_wrap = True
                for i, bullet in enumerate(bullets[:5]):
                    para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
                    para.text = bullet
                notes["body_strategies"].append("textbox_left_of_figure")
            except Exception:
                if bullets:
                    notes["body_strategies"].append(_fill_body(slide, bullets))
            if _add_picture_fit(slide, image_paths[0], 5.4, 1.6, 4.1, 3.8) is not None:
                notes["pictures_inserted"] += 1
            else:
                notes["pictures_skipped"].append({"page": index, "path": image_paths[0],
                                                  "reason": "generate_insert_failed"})
        elif bullets:
            notes["body_strategies"].append(_fill_body(slide, bullets))
        _notes(slide, page.get("notes") or "")

    try:
        prs.save(pptx_path)
    except Exception as exc:  # noqa: BLE001
        return {"built": False, "reason": "save_failed: %s" % str(exc)[:200]}

    notes.update({"built": True, "slides": len(prs.slides), "path": pptx_path,
                  "body_strategies": sorted(set(notes["body_strategies"]))})
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template", default="")
    ap.add_argument("--mode", default="generate")
    ap.add_argument("--starting-deck", default="")
    ap.add_argument("--target-pages", default="")
    args = ap.parse_args()
    ctx = json.load(open(args.pages, encoding="utf-8"))
    targets = [int(x) for x in args.target_pages.split(",") if x.strip().isdigit()]
    res = build(args.out, ctx.get("style", {}), ctx.get("pages", []),
                template=args.template, mode=args.mode,
                starting_deck=args.starting_deck, target_pages=targets)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("built") else 2


if __name__ == "__main__":
    raise SystemExit(main())
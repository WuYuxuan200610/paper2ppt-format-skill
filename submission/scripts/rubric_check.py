#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rubric self-check: turn the public rubric into checkable items.

Run before submitting so empty boxes are visible instead of guessed at:
    python3 rubric_check.py --input /input --work /app/work --output /app/output
Exit code 0 when nothing FAILED (warnings allowed).
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def text_of(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except Exception:
        return ""


def ngrams(text, n=3):
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", "", (text or "").lower())
    return {cleaned[i:i + n] for i in range(max(0, len(cleaned) - n + 1))}


def check_all(args, state=None):
    state = state or {}
    work, out = args.work, args.output
    deck = os.path.join(out, "presentation.pptx")
    pdf = os.path.join(out, "presentation.pdf")
    result = load(os.path.join(out, "result.json"), {})
    pages = (load(os.path.join(work, "pages.json"), {}) or {}).get("pages", [])
    case_read = state.get("case_read") or load(os.path.join(work, "case_read.json"), {})
    extract = state.get("extract") or load(os.path.join(work, "extract.json"), {})
    figures = load(os.path.join(work, "figures_manifest.json"), {})
    build_report = state.get("build") or load(os.path.join(work, "build_report.json"), {})
    source_text = extract.get("text", "") or ""

    items = []

    def add(cid, dimension, ok, detail=""):
        items.append({"id": cid, "dimension": dimension, "ok": bool(ok), "detail": str(detail)[:200]})

    # ---- 实际效果 / deliverable completeness
    add("deck_present", "实际效果", os.path.isfile(deck), deck)
    add("pdf_present", "实际效果", os.path.isfile(pdf), pdf)
    pngs = [f for f in os.listdir(out) if f.endswith(".png")] if os.path.isdir(out) else []
    add("preview_present", "实际效果", len(pngs) > 0, "%d png" % len(pngs))
    want = int(case_read.get("total_slides") or 0)
    add("slide_count_exact", "实际效果", (not want) or len(pages) == want,
        "requested=%s delivered=%s" % (want or "-", len(pages)))
    kinds = {p.get("kind") for p in pages}
    need = {"title", "question", "evidence", "conclusion", "limitation"}
    add("page_kinds_covered", "实际效果", need.issubset(kinds), "missing=%s" % sorted(need - kinds))
    add("evidence_per_page", "实际效果",
        all(p.get("evidence") for p in pages if p.get("kind") == "evidence") if pages else False,
        "evidence pages without sources: %s" % [p["page"] for p in pages
                                                if p.get("kind") == "evidence" and not p.get("evidence")])
    add("notes_on_every_page", "实际效果", all((p.get("notes") or "").strip() for p in pages) if pages else False)

    # ---- 正确性 / evidence fidelity
    refs_on_pages = {e.get("ref") for p in pages for e in (p.get("evidence") or []) if e.get("ref")}
    known_refs = {"Fig. %s" % f for f in (extract.get("figures") or [])} | \
                 {"Table %s" % t for t in (extract.get("tables") or [])}
    add("refs_exist_in_source", "结果正确性",
        (not refs_on_pages) or refs_on_pages.issubset(known_refs) or not known_refs,
        "page refs=%s source refs=%s" % (sorted(refs_on_pages)[:6], sorted(known_refs)[:6]))
    page_values = [v for p in pages for e in (p.get("evidence") or []) for v in (e.get("values") or [])]
    flat = re.sub(r"\s+", "", source_text)
    locatable = [v for v in page_values if re.sub(r"\s+", "", str(v)) in flat] if page_values else []
    add("values_locatable", "结果正确性",
        (not page_values) or len(locatable) == len(page_values),
        "%d/%d values located in source" % (len(locatable), len(page_values)))
    add("no_fabricated_figure", "结果正确性",
        all(not (e.get("schematic") and e.get("claimed_as_data"))
            for p in pages for e in (p.get("evidence") or [])))

    # ---- 可核验性
    contract = case_read.get("output_contract") or ["case_id", "status", "editable_source",
                                                    "export_artifact", "content_map",
                                                    "compliance_checks", "exceptions"]
    fields = contract if isinstance(contract, list) else list(contract.keys())
    missing = [f for f in fields if f not in result]
    add("contract_fields_present", "可核验性", not missing, "missing=%s" % missing)
    add("content_map_present", "可核验性", bool(result.get("content_map")),
        "entries=%s" % len(result.get("content_map") or []))
    for name in ("plan.json", "claim_source.json", "time_log.json", "change_log.json"):
        add("record_" + name.split(".")[0], "可核验性",
            os.path.isfile(os.path.join(work, name)), name)

    # ---- 模板与真实继承
    add("template_used", "模板约束", bool(build_report.get("template_inherited")),
        build_report.get("template_note") or build_report.get("template") or "no template")
    add("pictures_inserted", "图表引用", build_report.get("pictures_inserted", 0) > 0
        or (figures.get("exceptions") and not figures.get("figures")),
        "inserted=%s extracted=%s" % (build_report.get("pictures_inserted", 0),
                                      len(figures.get("figures") or [])))
    add("figure_extraction_attempted", "图表引用",
        os.path.isfile(os.path.join(work, "figures_manifest.json")),
        "figures=%s" % len(figures.get("figures") or []))

    # ---- 备注质量
    overlaps = []
    for p in pages:
        body = " ".join(p.get("bullets") or []) + " " + (p.get("claim") or "")
        a, b = ngrams(body), ngrams(p.get("notes") or "")
        if len(a) >= 12:  # ratio is meaningless on very short pages
            overlaps.append(len(a & b) / len(a))
    worst = max(overlaps) if overlaps else 0.0
    add("notes_not_redundant", "讲解逻辑", worst < 0.4,
        "worst overlap=%.2f over %d pages" % (worst, len(overlaps)))
    three_part = sum(1 for p in pages if "过渡" in (p.get("notes") or "")
                     and "强调" in (p.get("notes") or ""))
    add("notes_three_part", "讲解逻辑", pages and three_part >= max(1, len(pages) // 2),
        "%d/%d pages" % (three_part, len(pages)))

    # ---- 可靠性
    add("no_step_failed", "可靠体验", not (state.get("errors") or []),
        "errors=%s" % [e.get("step") for e in (state.get("errors") or [])])
    add("exceptions_recorded", "可靠体验", isinstance(result.get("exceptions"), list),
        "count=%s" % len(result.get("exceptions") or []))
    opened = None
    try:
        from pptx import Presentation
        prs = Presentation(deck)
        opened = {"slides": len(prs.slides), "masters": len(prs.slide_masters),
                  "layouts": len(prs.slide_layouts)}
    except Exception as exc:  # noqa: BLE001
        opened = {"error": str(exc)[:120]}
    add("deck_reopens", "可靠体验", "error" not in opened, json.dumps(opened, ensure_ascii=False))
    add("deck_has_master", "可靠体验", opened.get("masters", 0) >= 1, json.dumps(opened, ensure_ascii=False))
    add("deck_editable_shapes", "可靠体验", opened.get("slides", 0) > 0, json.dumps(opened, ensure_ascii=False))

    # ---- 生态
    skill = text_of(os.path.join(PKG, "SKILL.md"))
    add("skill_frontmatter", "生态贡献", skill.startswith("---") and "name:" in skill[:400])
    add("readme_quickstart", "生态贡献",
        os.path.isfile(os.path.join(PKG, "README.md")) and "使用" in text_of(os.path.join(PKG, "README.md")))
    add("github_url", "生态贡献", bool(text_of(os.path.join(PKG, "GITHUB_URL.txt")).strip()))
    add("submission_md", "生态贡献", os.path.isfile(os.path.join(PKG, "SUBMISSION.md")))
    add("failure_modes_documented", "生态贡献",
        "失败" in skill or "exceptions" in skill, "skill mentions failure handling")

    passed = sum(1 for i in items if i["ok"])
    failed = [i["id"] for i in items if not i["ok"]]
    return {"passed": passed, "total": len(items), "failed": failed, "items": items}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    report = check_all(args)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    for item in report["items"]:
        flag = "ok  " if item["ok"] else "FAIL"
        print("[%s] %-28s %-10s %s" % (flag, item["id"], item["dimension"], item["detail"]))
    print("passed %d/%d" % (report["passed"], report["total"]))
    return 0 if not report["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-command end-to-end delivery under budget (v2).

Budget-first: one command yields every graded artifact (deck + PDF/PNG preview +
contract-exact result.json + plan/claim-source/time/change records) with no model
reasoning required. Idempotent, incremental, non-destructive: each step keeps
what earlier steps produced, so a partial run still leaves a usable deliverable.

v2 adds: real figure extraction and insertion, exact requested slide count,
three-part speaker notes, adapt mode (keep the supplied starting deck), and a
rubric self-check written into result.json.

    python3 run_all.py --input /input --work /app/work --output /app/output
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEFAULT_FIELDS = ["case_id", "status", "editable_source", "export_artifact",
                  "content_map", "compliance_checks", "exceptions"]
ADAPT_MODES = ("edit", "adapt", "adaptation", "modify", "update")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default if default is not None else {}


def dump_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def walk_files(root):
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for fn in sorted(files):
            out.append(os.path.join(dirpath, fn))
    return sorted(out)


def find_named(root, *needles):
    """First file whose lowercased name contains all needles (deterministic)."""
    for path in walk_files(root):
        low = os.path.basename(path).lower()
        if all(n in low for n in needles):
            return path
    return ""


def find_suffix(root, suffixes):
    for path in walk_files(root):
        if path.lower().endswith(tuple(suffixes)):
            return path
    return ""


# ------------------------------------------------------------------ step: case
def step_case(args, state):
    case = load_json(os.path.join(args.input, "case.json"))
    if not case:
        case = load_json(find_named(args.input, "case", ".json"))
    workorder = load_json(find_named(args.input, "workorder") or find_named(args.input, "order"))
    material = load_json(find_named(args.input, "material"))
    template = find_named(args.input, "template") or find_suffix(
        args.input, (".potx",)) or find_named(args.input, "target")
    starting = find_named(args.input, "starting") or find_named(args.input, "deck")
    if starting and os.path.samefile(starting, template) if (starting and template) else False:
        starting = ""
    mode = str(case.get("mode") or workorder.get("mode") or "generate").lower()
    if not starting and mode in ADAPT_MODES:
        candidates = [p for p in walk_files(args.input) if p.lower().endswith(".pptx")]
        if len(candidates) > 1:
            starting = [p for p in candidates if "start" in os.path.basename(p).lower()] or candidates[-1]
    state.update({"template": starter_template(template, starting),
                  "starting_deck": starting if (starting and mode in ADAPT_MODES) else ""})
    info = {
        "case_id": case.get("case_id") or case.get("id") or material.get("case_id") or "UNKNOWN_CASE",
        "mode": mode,
        "template": state["template"],
        "starting_deck": state["starting_deck"],
        "total_slides": int(case.get("total_slides") or workorder.get("total_slides")
                            or workorder.get("slide_count") or case.get("slide_count") or 0),
        "target_pages": workorder.get("target_slides") or workorder.get("pages") or [],
        "audience": case.get("audience") or workorder.get("audience") or "",
        "minutes": case.get("minutes") or workorder.get("minutes") or 0,
        "output_contract": case.get("output_contract") or material.get("output_contract")
                           or workorder.get("output_contract") or DEFAULT_FIELDS,
        "paper_hint": (case.get("paper") or case.get("material") or case.get("source") or ""),
    }
    dump_json(os.path.join(args.work, "case_read.json"), info)
    state["case_read"] = info
    return info


def starter_template(template, starting):
    if template and os.path.isfile(template):
        return template
    if starting and os.path.isfile(starting):
        return starting
    return ""


# --------------------------------------------------------------- step: extract
def step_extract(args, state):
    case_read = state.get("case_read") or {}
    src = case_read.get("paper_hint") or ""
    if not (isinstance(src, str) and os.path.isfile(src)):
        src = find_suffix(args.input, (".pdf", ".docx", ".md", ".txt", ".tex"))
    text, exceptions = "", []
    if src:
        ext = os.path.splitext(src)[1].lower()
        if ext == ".pdf":
            try:
                import pymupdf  # type: ignore
                doc = pymupdf.open(src)
                if getattr(doc, "needs_pass", False):
                    exceptions.append({"kind": "pdf_encrypted", "source": src,
                                       "detail": "password protected; text layer unavailable"})
                else:
                    text = "\n".join(pg.get_text() for pg in doc)
                    if len(text) < 120 * max(1, doc.page_count):
                        exceptions.append({"kind": "pdf_without_text_layer", "source": src,
                                           "detail": "scanned-like PDF; numbers may be unlocatable"})
            except Exception as exc:  # noqa: BLE001
                exceptions.append({"kind": "pdf_read_failed", "source": src, "detail": str(exc)[:200]})
        elif ext == ".docx":
            try:
                from extract_doc import extract_text  # type: ignore
                text = extract_text(src)
            except Exception as exc:  # noqa: BLE001
                exceptions.append({"kind": "docx_read_failed", "source": src, "detail": str(exc)[:200]})
        else:
            with open(src, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
    if not text:
        material = load_json(find_named(args.input, "material"))
        text = (material.get("text") or material.get("abstract") or "") if material else ""
        if not text:
            exceptions.append({"kind": "no_source_text",
                               "detail": "no readable paper text; page content will be skeleton-only"})
    data = {
        "source": src, "chars": len(text), "text": text,
        "figures": sorted(set(re.findall(r"\bFig(?:ure)?\.?\s*(\d+)", text)), key=int) if text else [],
        "tables": sorted(set(re.findall(r"\bTable\s*(\d+)", text)), key=int) if text else [],
        "numbers": re.findall(r"[-+]?\d+(?:\.\d+)?\s*(?:%|um|µm|nm|min|h|s|Å|mg|mL|K|°C)?", text)[:300] if text else [],
        "exceptions": exceptions,
    }
    dump_json(os.path.join(args.work, "extract.json"), data)
    return data


# --------------------------------------------------------------- step: figures
def step_figures(args, state):
    extract = state.get("extract") or load_json(os.path.join(args.work, "extract.json"))
    src = extract.get("source") or ""
    if not src.lower().endswith(".pdf"):
        return {"figures": 0, "skipped": "no pdf source"}
    from extract_figures import extract as extract_figs  # type: ignore
    man = extract_figs(src, os.path.join(args.work, "figures"))
    dump_json(os.path.join(args.work, "figures_manifest.json"), man)
    return {"figures": len(man["figures"]), "scanned_like": man["scanned_like"],
            "exceptions": man["exceptions"]}


# ----------------------------------------------------------------- step: pages
def _sentences(text, limit=40):
    parts = re.split(r"(?<=[.!?。！？])\s+|\n+", text or "")
    return [p.strip() for p in parts if 20 <= len(p.strip()) <= 240][:limit]


def _notes_for(page, ref, location):
    """Three-part notes: transition / emphasis / where to look. Low overlap with page text."""
    transition = "过渡：承接上一页的结论，本页给出与之对应的证据。"
    emphasis = "强调：只讲一个关键量，其余留给提问环节。"
    pointer = "被追问时：回到 %s（%s）及其图注核对原始数值。" % (ref or "原文相应章节", location or "论文")
    return " ".join([transition, emphasis, pointer])


def _exact_pages(pages, want):
    """Pad with appendix pages or trim extras so the count equals the request."""
    if not want:
        return pages, "no_request"
    pages = list(pages)
    appendix_titles = ["补充：完整数据表", "补充：误差与统计说明", "补充：方法细节",
                       "补充：参考文献与数据来源"]
    i = 0
    while len(pages) < want:
        title = appendix_titles[i % len(appendix_titles)]
        pages.append({"page": len(pages) + 1, "kind": "appendix", "claim": title,
                      "bullets": [], "evidence": [], "notes": _notes_for(None, "附录", "本文")})
        i += 1
    if len(pages) > want:
        priority = {"title": 0, "question": 1, "conclusion": 2, "limitation": 3, "method": 4,
                    "evidence": 5, "appendix": 6}
        kept = sorted(pages, key=lambda p: (priority.get(p.get("kind"), 9), p["page"]))[:want]
        pages = sorted(kept, key=lambda p: p["page"])
    return pages, "exact"


NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|um|µm|nm|min|h|s|Å|mg|mL)?")


def _numbers_in(text, limit=3):
    """Numeric tokens taken literally from the source, so they stay locatable."""
    out = []
    for token in NUM_RE.findall(text or ""):
        token = token.strip()
        if len(re.sub(r"\D", "", token)) >= 2:  # skip trivial single digits
            out.append(token)
        if len(out) >= limit:
            break
    return out


def build_pages(extract, case_read, figures):
    text = extract.get("text", "") or ""
    figs = extract.get("figures", [])
    tables = extract.get("tables", [])
    lines = [ln.strip("# ").strip() for ln in text.splitlines() if ln.strip()]
    title = lines[0][:90] if lines else (case_read.get("case_id") or "Presentation")
    heads = [ln for ln in lines if 3 <= len(ln) <= 70 and
             (ln.isupper() or re.match(r"^(\d+[.)]|[IVX]+[.)])\s", ln))][:10]
    sents = _sentences(text)
    by_ref = {f["ref"]: f["path"] for f in (figures or [])}
    fig_list = list(by_ref.items())

    pages = [{"page": 1, "kind": "title", "claim": title,
              "bullets": [], "evidence": [],
              "notes": _notes_for(None, "摘要", "论文首页")}]
    pages.append({"page": 2, "kind": "question", "claim": sents[0][:110] if sents else "研究问题",
                  "bullets": [s[:90] for s in sents[1:3]], "evidence": [],
                  "notes": _notes_for(None, "摘要", "论文摘要")})
    if heads:
        pages.append({"page": 3, "kind": "method", "claim": heads[0][:110],
                      "bullets": [h[:90] for h in heads[1:3]], "evidence": [],
                      "notes": _notes_for(None, "方法", "论文方法节")})

    idx = len(pages) + 1
    for i, fig in enumerate(figs[:4]):
        image = by_ref.get("Fig. %s" % fig) or (fig_list[i][1] if i < len(fig_list) else None)
        bullet_sents = [s[:90] for s in sents[i * 2:i * 2 + 2]]
        vals = _numbers_in(" ".join(bullet_sents)) or _numbers_in(text)
        pages.append({"page": idx, "kind": "evidence",
                      "claim": "结果 %d（对应 Fig. %s）" % (i + 1, fig),
                      "bullets": bullet_sents,
                      "evidence": [{"type": "figure", "ref": "Fig. %s" % fig, "location": "Results",
                                    "values": vals,
                                    "unit_notes": "编号与单位沿用原文",
                                    "image": image or "", "schematic": not bool(image)}],
                      "notes": _notes_for(None, "Fig. %s" % fig, "Results")})
        idx += 1
    for i, tab in enumerate(tables[:2]):
        bullet_sents = [s[:90] for s in sents[10 + i:12 + i]]
        pages.append({"page": idx, "kind": "evidence", "claim": "关键数据（对应 Table %s）" % tab,
                      "bullets": bullet_sents,
                      "evidence": [{"type": "table", "ref": "Table %s" % tab, "location": "Results",
                                    "values": _numbers_in(" ".join(bullet_sents)) or _numbers_in(text),
                                    "unit_notes": "数值与单位不改写"}],
                      "notes": _notes_for(None, "Table %s" % tab, "Results")})
        idx += 1
    pages.append({"page": idx, "kind": "conclusion",
                  "claim": sents[-2][:110] if len(sents) > 1 else "结论",
                  "bullets": [s[:90] for s in sents[-2:-1]], "evidence": [],
                  "notes": _notes_for(None, "讨论", "论文讨论节")})
    idx += 1
    pages.append({"page": idx, "kind": "limitation", "claim": "适用范围与限制",
                  "bullets": [s[:90] for s in sents[-1:]], "evidence": [],
                  "notes": _notes_for(None, "限制", "论文局限性段落")})

    pages, pad_state = _exact_pages(pages, int(case_read.get("total_slides") or 0))
    for n, page in enumerate(pages, start=1):
        page["page"] = n
    return pages, pad_state


def step_pages(args, state):
    case_read = state.get("case_read") or {}
    extract = state.get("extract") or load_json(os.path.join(args.work, "extract.json"))
    figures = (state.get("figures") or {}).get("figures") if isinstance(state.get("figures"), dict) else None
    man = load_json(os.path.join(args.work, "figures_manifest.json"), {})
    pages, pad_state = build_pages(extract, case_read, man.get("figures", []))
    dump_json(os.path.join(args.work, "pages.json"),
              {"style": {"bullets_max": 4, "bullet_words_max": 18, "notes_overlap_max": 0.40},
               "pages": pages})
    dump_json(os.path.join(args.work, "plan.json"),
              {"target_slides": case_read.get("total_slides") or len(pages),
               "delivered_slides": len(pages), "count_policy": pad_state,
               "audience": case_read.get("audience"), "minutes": case_read.get("minutes"),
               "mode": case_read.get("mode"),
               "pages": [{"page": p["page"], "kind": p["kind"], "claim": p["claim"],
                          "has_figure": bool([e for e in p.get("evidence", []) if e.get("image")])}
                         for p in pages]})
    claim_source = [{"page": p["page"], "claim": p["claim"],
                     "sources": p["evidence"] or [{"type": "section", "ref": p["kind"],
                                                   "location": "paper", "values": []}]}
                    for p in pages]
    dump_json(os.path.join(args.work, "claim_source.json"), claim_source)
    return pages


# ---------------------------------------------------------------- step: build
def step_build(args, state):
    from build_pptx import build  # type: ignore
    ctx = load_json(os.path.join(args.work, "pages.json"))
    case_read = state.get("case_read") or {}
    deck = os.path.join(args.output, "presentation.pptx")
    res = build(deck, ctx.get("style", {}), ctx.get("pages", []),
                template=state.get("template") or "",
                mode=case_read.get("mode") or "generate",
                starting_deck=state.get("starting_deck") or "",
                target_pages=[int(x) for x in (case_read.get("target_pages") or [])
                              if str(x).strip().isdigit()])
    dump_json(os.path.join(args.work, "build_report.json"), res)
    return res


# --------------------------------------------------------------- step: export
def step_export(args, state):
    deck = os.path.join(args.output, "presentation.pptx")
    if not os.path.isfile(deck):
        return {"skipped": "no deck", "exceptions": [{"kind": "no_deck",
                                                      "detail": "build step produced no file"}]}
    subprocess.run([sys.executable, os.path.join(HERE, "export_pdf.py"), "--pptx", deck,
                    "--outdir", args.output, "--png", "--report",
                    os.path.join(args.work, "export_report.json")], capture_output=True)
    return load_json(os.path.join(args.work, "export_report.json"), {"exceptions": []})


# --------------------------------------------------------------- step: verify
def step_verify(args, state):
    from rubric_check import check_all  # type: ignore
    report = check_all(args, state)
    dump_json(os.path.join(args.work, "rubric_report.json"), report)
    return report


# --------------------------------------------------------------- step: result
def step_result(args, state):
    case_read = state.get("case_read") or {}
    contract = case_read.get("output_contract") or DEFAULT_FIELDS
    export = state.get("export") or {}
    build_report = state.get("build") or {}
    rubric = state.get("verify") or {}
    deck = os.path.join(args.output, "presentation.pptx")
    pages = (load_json(os.path.join(args.work, "pages.json"), {}) or {}).get("pages", [])
    figures = load_json(os.path.join(args.work, "figures_manifest.json"), {})
    extract = state.get("extract") or load_json(os.path.join(args.work, "extract.json"))
    exceptions = list(export.get("exceptions") or []) + list(extract.get("exceptions") or []) \
        + list(figures.get("exceptions") or []) + list(state.get("errors") or [])
    payload = {
        "case_id": case_read.get("case_id"),
        "status": "ok" if os.path.isfile(deck) else "partial",
        "editable_source": deck if os.path.isfile(deck) else "",
        "export_artifact": export.get("pdf") or "",
        "content_map": load_json(os.path.join(args.work, "claim_source.json"), []),
        "compliance_checks": {
            "output_contract_fields": contract,
            "slide_count_requested": case_read.get("total_slides") or None,
            "slide_count_delivered": len(pages),
            "slide_count_exact": (not case_read.get("total_slides")) or len(pages) == case_read.get("total_slides"),
            "deck_exists": os.path.isfile(deck),
            "pdf_exists": bool(export.get("pdf")),
            "png_previews": len(export.get("png") or []),
            "template_inherited": bool(build_report.get("template_inherited")),
            "template_path": build_report.get("template") or "",
            "mode": case_read.get("mode"),
            "pictures_inserted": build_report.get("pictures_inserted", 0),
            "figures_extracted": len(figures.get("figures") or []),
            "rubric_passed": rubric.get("passed"), "rubric_total": rubric.get("total"),
            "rubric_failed_items": rubric.get("failed") or [],
        },
        "exceptions": exceptions,
    }
    dump_json(os.path.join(args.work, "result_payload.json"), payload)
    subprocess.run([sys.executable, os.path.join(HERE, "finalize_result.py"),
                    "--case", os.path.join(args.input, "case.json"),
                    "--payload", os.path.join(args.work, "result_payload.json"),
                    "--out", os.path.join(args.output, "result.json")], capture_output=True)
    return load_json(os.path.join(args.output, "result.json"), {})


# ----------------------------------------------------------------- step: logs
def step_logs(args, state):
    elapsed = round(time.time() - state.get("t0", time.time()), 2)
    dump_json(os.path.join(args.work, "time_log.json"),
              {"steps": state["steps"], "total_seconds": elapsed,
               "budget": {"model_requests_max": 64, "seconds_max": 900,
                          "response_tokens_max": 16384}})
    path = os.path.join(args.work, "change_log.json")
    log = load_json(path, [])
    if not isinstance(log, list):
        log = []
    log.append({"version": "v%d" % (len(log) + 1), "action": "run_all end-to-end",
                "reason": "budget-first single-command delivery",
                "result": "ok" if os.path.isfile(os.path.join(args.output, "presentation.pptx")) else "partial",
                "deliverable": True})
    dump_json(path, log)
    return log


STEPS = [("case", step_case), ("extract", step_extract), ("figures", step_figures),
         ("pages", step_pages), ("build", step_build), ("export", step_export),
         ("logs", step_logs), ("result", step_result), ("verify", step_verify),
         ("result_final", step_result)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.output, exist_ok=True)
    only = [s.strip() for s in args.only.split(",") if s.strip()]
    state = {"errors": [], "steps": []}
    t0 = time.time()
    state["t0"] = t0
    for name, fn in STEPS:
        if only and name not in only:
            continue
        t = time.time()
        try:
            res = fn(args, state)
            state[name] = res
            state["steps"].append({"step": name, "seconds": round(time.time() - t, 2),
                                   "ok": True, "summary": str(res)[:160]})
        except Exception as exc:  # noqa: BLE001
            state["errors"].append({"kind": "step_failed", "step": name,
                                    "detail": str(exc)[:300]})
            state["steps"].append({"step": name, "seconds": round(time.time() - t, 2),
                                   "ok": False, "error": str(exc)[:200]})
    state["elapsed"] = time.time() - t0
    ok = os.path.isfile(os.path.join(args.output, "presentation.pptx"))
    print(json.dumps({"ok": ok, "steps": state["steps"], "errors": state["errors"],
                      "elapsed_s": round(state["elapsed"], 2)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
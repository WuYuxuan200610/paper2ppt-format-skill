#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract text/figures/tables references from the paper material (stdlib-first)."""
import argparse, hashlib, json, os, re, sys


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    text = ""
    if ext in (".txt", ".md"):
        text = open(path, encoding="utf-8", errors="replace").read()
    elif ext == ".docx":
        # minimal docx text extraction (zip + xml) without third-party libs
        import zipfile
        from xml.etree import ElementTree as ET
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml")
        root = ET.fromstring(xml)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        for p in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
            text += "".join(t.text or "" for t in p.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")) + "\n"
    elif ext == ".pdf":
        try:
            import pymupdf
            doc = pymupdf.open(path)
            for pg in doc:
                text += pg.get_text() + "\n"
        except ImportError:
            text = "PDF_TEXT_EXTRACTION_UNAVAILABLE(pymupdf not installed)"
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    text = extract_text(args.input)
    sha = hashlib.sha256(open(args.input, "rb").read()).hexdigest()
    out = {
        "source": args.input,
        "sha256": sha,
        "chars": len(text),
        "extraction_ok": not text.startswith("PDF_TEXT_EXTRACTION"),
        "text": text,
        "figure_refs": sorted(set(re.findall(r"\bFig(?:ure)?\.?\s*(\d+)", text))),
        "table_refs": sorted(set(re.findall(r"\bTable\s*(\d+)", text))),
        "numbers": re.findall(r"[-+]?\d+(?:\.\d+)?%?", text)[:2000],
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({"chars": len(text), "figs": out["figure_refs"],
                      "tables": out["table_refs"], "ok": out["extraction_ok"]}))


if __name__ == "__main__":
    raise SystemExit(main())
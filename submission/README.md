# paper2ppt-format — 学术 PPT 模板与格式适配（Agentic Science Playground 参赛作品）

模板真实套用、版式约束、字体颜色、图表适配、批量一致性与导出渲染核验。
见 `SKILL.md`（入口）、`rules/format-rules.md`、`scripts/`（含 fit_check.py）、`config/skill.yaml`。

## 使用
1. 输入论文 + 模板 pptx + `case.json`；
2. `python3 scripts/fit_check.py --inspect --deck <template> --out work/template_map.json`；
3. 按 SKILL Phase 1-4 规划版式/字体/图表/批量统一；
4. `python3 scripts/fit_check.py --check --deck output/presentation.pptx --out work/fit_report.json`；
5. 渲染 PDF/PNG 逐页核对，交付 `result.json`（case_id + output_contract + fit_report）。

依赖：Python 3；可选 python-pptx、pymupdf。License: MIT

## 预算与契约（重要）
运行预算 64 请求 / 900 秒 / 单响应 16384 tokens；先交付、再打磨。
- `python3 scripts/finalize_result.py --case /input/case.json --payload /app/work/result_payload.json --out /app/output/result.json`
  （按案例 output_contract 逐字生成字段）
- `python3 scripts/export_pdf.py --pptx /app/output/presentation.pptx --outdir /app/output --png`

## 一键交付
```sh
python3 scripts/run_all.py --input /input --work /app/work --output /app/output
python3 scripts/rubric_check.py --input /input --work /app/work --output /app/output
```
`run_all.py` 产出 pptx + PDF/PNG + 契约 result.json + plan/claim_source/time/change 记录；
`rubric_check.py` 输出 31 条评分自检（提交前应全绿）。

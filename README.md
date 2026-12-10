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
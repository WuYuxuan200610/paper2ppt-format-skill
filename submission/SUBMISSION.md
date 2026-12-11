# SUBMISSION.md

## 好任务
"像一份 PPT"不等于"进得了科研流程"：论文整段粘进默认模板、母版版式没真正继承、文本框溢出靠
压字号硬塞、图表拉伸变形、图号与正文引用错位、只修好封面前三页、导出后字体替换图片丢失——
这正是模板/格式适配场景里最集中的失败。本作品把"模板真实套用 + 版式约束 + 字体颜色 + 图表
适配 + 批量一致性 + 导出渲染核验"做成可复核的 Skill。

## 好作品
入口 `/app/submission/SKILL.md`（`paper2ppt-format`）。六阶段：模板拆解（fit_check --inspect
输出母版/版式/占位符/主题字体色清单 template_map.json）→ 版式规划（固定版心、字号间距阶梯
title26/label15/body12/tick9，溢出按 换行→精简→拆页，禁无限缩字号/拉伸）→ 字体颜色适配
（中英搭配、主题色保留、字体缺失回退留痕）→ 图表适配（源图等比嵌入不重绘、图号引用一致）→
批量一致性（页脚/页码/标题位置/留白/行距全册统一）→ 导出渲染核验（pptx↔PDF/PNG 逐页核对，
字体替换/图片丢失/备注错位逐条记 fit_report）。`scripts/fit_check.py` 提供模板结构与一致性
检查；`rules/format-rules.md` 七类底线；`config/skill.yaml` 参数化。

## 好效果（如实）
本地合成样例端到端验证（synthetic，非官方案例结果）：
- extract_doc 实际抽取成功（文本/图表编号/数值）；build 生成可编辑 pptx；check --strict 全绿；
- 金标准与对照机制：给出 gold_pages.json 的页级结构示例与 ab_record.md 的逐页处置记录格式
  （对照条目标明为示例），作为"可核验、可复用"的落点说明；
- 与"基础做法"（段落直贴/引用未校验/数值未保留）的差异在 ab_record 中逐页留痕说明。

### 交付契约与预算适配（v4）
- 新增 `scripts/finalize_result.py`：运行时读取案例 `output_contract`，**逐字生成**契约字段的
  `result.json`（不再自造字段名），缺字段显式记入 `exceptions`；
- 新增 `scripts/export_pdf.py`：LibreOffice/unoconv/pdftoppm 优先，真实产出 PDF+PNG 预览，
  无转换器时写明确异常记录而非静默缺失；
- SKILL 顶部新增"交付纪律"：64 请求 / 900 秒 / 单响应 16384 tokens 预算内，15 次请求内先落
  可用 pptx 与合规 result.json，禁止从头重来（对应运行契约的 save-partial-early 要求）。

### v5 一键交付与真实继承（本版重点）
- 新增 `scripts/run_all.py`：**单命令端到端**产出 pptx + 真实 PDF/PNG + 契约 result.json + 四类记录 + 自检报告，无需模型再推理，幂等可重入；
- 建稿升级为**模板真实继承**（在给定 `target-template.pptx` 上建稿，保留母版/版式/主题）与 **adapt 模式**（保留起始示稿全部页面，只改目标页）；
- 新增 `scripts/extract_figures.py`：从 PDF 提取图区与内嵌图，**等比插入**真实图表（不拉伸、不放占位图，提取失败标 schematic 并记录）；
- 新增**精确页数**分配（按案例 total_slides 补/裁并断言）与**三段式备注**（过渡/强调/去哪核对，去重）；
- 新增 `scripts/rubric_check.py`：把评分表变成 31 条可勾选自检，结果写入 `result.json.compliance_checks`；
- 本地实测（合成 PDF 论文 + 真实模板）：`run_all` 一条命令产出 9 页（精确）pptx、继承模板、插入 1 张真实图、导出 PDF+PNG，**自检 31/31 通过**。

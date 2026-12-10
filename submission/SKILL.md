---
name: paper2ppt-format
description: >
  学术 PPT 模板与格式适配：把论文内容真实套进指定模板（母版/版式/占位符继承关系可查），
  在固定版心内完成版式约束（溢出/长标题/多图并排/跨页一致、字号间距阶梯）、中英文字体搭配与
  主题色、图表适配（不拉伸变形、图号引用一致）、整册批量一致性（页脚/页码/标题位置/留白），
  并做导出渲染核验（pptx↔PDF/PNG 一致，字体替换/图片丢失/备注错位留痕），交付可复跑复核。
metadata:
  version: "1.0.0"
  author: "bohr63116b"
  categories: ["presentation", "template-fit", "scientific-communication"]
---

# 学术 PPT 模板与格式适配（paper2ppt-format）

在给定模板中把源论文与图表**真实套用**：母版/版式/占位符继承可查，内容与源材料逐页对得上，
整册版式与导出可被他人按记录复跑并逐页核对。禁止"封面前三页像样、其余旧模板"的假适配。

本 Skill 基准目录记作 `$SKILL_DIR`（Harbor 下 `/skills/weekly-skill`）。`rules/`、`config/`、
`scripts/` 均在其下。

## 触发条件

输入为 `case.json` + `task.md` + 论文材料 + **指定模板/起始示稿（pptx）**，任务属于
"把论文套进模板/做版式与格式统一/批量一致性"时触发。

## 总流程

拆解模板结构 → 版式规划 → 内容写入与字体适配 → 图表适配 → 批量一致 → 导出渲染核验 → 交付。

## Phase 0｜读取与模板拆解

1. 读 `case.json`（case_id/task.md/材料/模板路径/output_contract）；`scripts/extract_doc.py`
   抽取论文文本/图/表/数值。
2. 拆模板：用 `scripts/fit_check.py --inspect` 输出**母版/版式/占位符清单**（布局 id、占位符
   类型与索引、主题字体/主题色、页脚/页码元素位置）→ `work/template_map.json`。
3. 记录输入与模板 SHA-256、工具版本。

## Phase 1｜版式规划（固定版心内）

- 每页选定正确版式（如 Title and Content）；**主题字体/主题色保留**，不覆盖主题；
- 内容映射到占位符：标题→标题占位符，正文→正文占位符，页脚/页码由母版承载不改动；
- **字号与间距阶梯**：title 24–28 / label 14–18 / body 11–14 / tick 9–10（可被 case 覆盖），
  按层级统一，不靠无限缩字号硬塞；
- 溢出处理：长标题→语义不变换行/精简短语；多图并排→按版心等比缩放（保纵横比）；
  大表格→拆页/缩到可读的"引用跳转页+关键节选"，禁止拉伸变形。

## Phase 2｜字体与颜色适配

- 中英文搭配：中文正文（如 微软雅黑/思源黑体）+ 西文（模板主题字体），字号层级一致；
- 主题色 vs 强调色：数据强调用主题强调色；对比度保证打印可读；
- 字体缺失：运行时探测当前环境有无所需字体，缺失→选用等价回退字体并记入
  `uncertainties`/`fit_report`（不静默错乱）。

## Phase 3｜图表适配

- 图按原纵横比缩放、嵌入源图（不重绘、不凭空生成）；图片源缺失→记 missing，不顶替；
- 图号与正文引用沿用论文原编号；页内图注与图上标注与论文一致。

## Phase 4｜批量一致性

- 整册统一：页脚（单位/会议名）、页码位置与格式、标题位置、左右留白、字号与行距阶梯；
- `scripts/fit_check.py --check` 自动核验：占位符用量、字号阶梯、字体族一致性、页脚/页码
  元素一致性、图纵横比未变、导出预览存在。

## Phase 5｜导出渲染核验（横切）

- pptx 导出 PDF/PNG（LibreOffice/pymupdf 可行路径），逐页检查：文字溢出、字体被替换、
  图片丢失/裁切、备注错位；偏差逐条记入 `fit_report` 与版本记录；
- 交付：源文件 pptx + 导出件 + `result.json`（case_id + output_contract + status/
  uncertainties + template_map 摘要 + fit_report）。

## 页级金标准与对照留痕（评分可核验性 / 增益证据 / 生态复用的落点）

1. **页级金标准**：每案例必产出 `work/gold_pages.json`，结构：
   `[{"page":1,"claim":"一页一句主张","kind":"title|question|method|evidence|conclusion|limitation",
     "evidence":[{"type":"figure|table|section|data","ref":"Fig. 3","location":"p.7 §2.3",
                  "values":["…"],"unit_notes":"…"}],
     "notes":"过渡/强调/被问时的补充证据","template":"版式与槽位说明"}]`
   - 页级金标准是"他人逐页核对并复跑"的依据；`evidence.ref` 必须与论文实际编号一致；
   - 金标准同时记录模板继承关系（母版/版式/占位符），模板映射可查；
2. **对照留痕**：每案例必产出 `work/ab_record.md`，逐页记录本稿相对"基础做法"的修正动作，
   格式：`| 页 | 基础做法的典型问题 | 本稿处置 |`（如：Fig.3 引用修正 / n=328 数值保留 /
   页脚模板继承 / 溢出处置）；逐页条目仅记本稿真实处置，不夸大。
3. 金标准与对照记录路径连同输入 SHA、工具版本、版本记录一并写入 `result.json.evidence`。

## 边界

- 不负责论文精读结论生成、科研绘图美化、学术写作润色；
- 只对"模板真实套用、版式统一、内容对得上、导出可复跑"负责。
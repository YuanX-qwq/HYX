---
name: pdf-document-parser
description: 科研 PDF 结构化解析 Skill：按版面顺序还原多栏正文、章节层级、表格行列、公式与特殊字符，并让每个结果块可回溯到原文页码与区块。用于阅读类任务的文献文档解析案例。
---

# 文献文档解析 Skill（阅读01）

## 1. 用途与适用条件

本 Skill 用于把一篇科研 PDF **解析成可用、可核验的结构化结果**：正文按阅读顺序输出、章节层级清晰、表格还原为行列结构、公式与特殊字符保真，并且每个结果块都能指回原文页码与区块。

- **触发**：任务要求"解析 PDF / 提取正文 / 还原表格 / 识别章节 / 提取公式 / 处理扫描件"。
- **不触发**：翻译、问答、总结、知识图谱等其它阅读任务；那些任务另用对应 Skill。
- **边界**：图表与公式按**结构元素**识别（位置、题注、编号、行列、上下标），不要求理解其科学含义。

## 2. 输入读取（每次必做，先读再动手）

按顺序执行，不要跳过：

1. 读 `/input/case.json`。记录其中全部字段，重点是 `case_id`、`output_contract`（或等价字段名：`contract` / `required_fields` / `expected_outputs` / `schema`）与材料文件路径。**`case_id` 与 `output_contract` 的全部字段必须原样进入最终 `result.json`**。
2. 读 `/input/task.md`。确认本案例要求的解析范围、输出格式与约束（如"只解析第 2 节""需要 Markdown 表格""需要公式编号对照"）。
3. 列出材料目录，读取**实际文件**（`.pdf` 及可能的附属文件）。**不依据文件名/标签假设内容**，以实际打开为准。
4. 检查 PDF 是否有文字层：若提取的文字接近空、却有很多页面图像，则判定为扫描件，走 OCR 路径。

## 3. 目录与工具约定

- 工作目录 `/app/work`：放中间文件（提取文本、中间 JSON、临时渲染图）。
- 输出目录 `/app/output`：放最终结果与可编辑产物。
- 工具优先级：平台提供的 `pdf-text-tool`（文字层提取+版面信息）、`pdf-render-tool`（页面渲染为图）、`ocr-tool`（无文字层时）、`scientific-python`（Python 脚本处理）。**能脚本化处理的就用脚本，不要靠"看着像"的猜测补齐**。

## 4. 执行流程

### 步骤 A：版面与文字层诊断
- 用 `pdf-text-tool` 提取每页文本与版面块（含块坐标、字体大小、是否页眉页脚）。
- 判断：双栏/单栏、是否有表格线、是否扫描件、是否有公式（Unicode 数学符号或乱码区）。

### 步骤 B：阅读顺序还原（"排得对"）
1. 按**版面坐标**判定栏序：双栏时按"左栏读完再读右栏"（注意少数期刊右栏优先，以实际版式为据）。
2. 页眉/页脚、期刊名、页码、DOI 行**单独归入元数据**，不混入正文；正文段落之间不得因分栏而串行。
3. 跨页/跨栏段落：以句末标点与段首缩进判断续接，合并为一段并在 `sources` 记录跨页区间。

### 步骤 C：章节结构识别（"拆得清"）
- 识别标题层级（字号+编号，如 "1 / 1.1 / Abstract / Introduction / References"），输出多级章节树。
- 摘要、正文各节、图表题注、脚注、参考文献各自成区，不互相混杂。

### 步骤 D：表格与公式
- 表格：优先用 `pdf-text-tool` 的表格检测或 Python 的 `pdfplumber`/`camelot` 还原行列；跨行跨列、合并单元格、多层表头、跨页续表要标注 `rowspan/colspan` 与 `续表`。输出 Markdown 表格 + 结构化 JSON。
- 公式：按编号（如 `(1)`）定位，保留上下标与希腊字母（可用 LaTeX 或 Unicode），给出"原文对照"与页码；读不出的符号如实标 `[unreadable]`，不得臆造。

### 步骤 E：扫描件 / 无文字层
- 用 `pdf-render-tool` 渲染页面，`ocr-tool` 识别；OCR 低置信度区域在 `uncertainty` 标注，不回填猜测内容。

### 步骤 F：逐项回链（"核得回"）
- 每个章节、段落、表格、公式、图表都带 `sources`：`page`（页码）、`region`（区块/栏位）、可选 `quote`（原文短引）。
- 读不出的部分显式标 `status: unable` 与原因，**不靠猜补齐**。

## 5. 关键规则与检查清单（评分对焦）

- **提得全**：正文、图表题注、脚注、参考文献逐字提取；不漏行、不丢段；页眉页脚不混入正文。
- **排得对**：多栏不串栏、不错行；相邻段落不被拼成一句。
- **拆得清**：章节层级、表格行列与单元格归属、公式上下标与希腊字母可继续处理。
- **核得回**：每段文字、每张表格可指回原文页码与区块；读不出的如实标注。
- 输出前自查：① 是否有段落被截断或串栏；② 表格行列是否与原文一致；③ 公式符号是否失真；④ 每个结果块是否有来源定位。

## 6. result.json 输出规范

写 `/app/output/result.json`，结构如下（`<...>` 为占位，`output_contract` 字段原样透传）：

```json
{
  "case_id": "<case.json 中的 case_id 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<一句话说明，partial/unable 时必填原因>",
  "<output_contract 字段1>": "<对应结果>",
  "<output_contract 字段2>": "<对应结果>",
  "document": { "title": "...", "authors": [], "affiliations": [], "abstract": "...", "sections": [{"level":1,"number":"1","heading":"...","content":"...","sources":[{"page":1,"region":"左栏","quote":"..."}]}], "tables":[{"id":"Table 1","caption":"...","rows":[[...]],"colspans":[],"sources":[...]}], "formulas":[{"id":"(1)","latex":"...","page":2,"sources":[...]}], "figures":[{"id":"Fig. 1","caption":"...","page":3,"sources":[...]}], "references":[{"index":1,"text":"...","sources":[...]}] },
  "sources": [{"id":"src-1","type":"page|region|field|figure|table|formula","page":1,"region":"左栏上1/3","quote":"原文短引"}],
  "uncertainty": [{"item":"<对象>","level":"low|medium|high","reason":"OCR 低置信度 / 符号不可辨 / 跨页续接存疑"}],
  "change_records": [{"at":"<ISO时间>","action":"<变更>","reason":"<原因>"}]
}
```

- 若还产出可编辑中间文件（如 `parsed_document.md`、`tables.json`），一并写入 `/app/output/`，并在 `result.json` 中指向它们。
- **诚实原则**：`status=partial` 时必须写清缺口；材料缺失/无法判断/冲突分别说明；不编造数据。

## 7. 异常与边界

| 情况 | 处置 |
|---|---|
| 加密 PDF / 无法打开 | `status=unable`，`status_detail` 写"PDF 加密/无法读取"，仍给出能定位到文件的信息 |
| 无文字层扫描件 | 走 OCR；低置信度进 `uncertainty`，不硬填 |
| 图片型表格 | 渲染后用 OCR 或人工可读化，标注来源与置信度 |
| 乱码字体 | 记录字体异常与可读范围，`uncertainty` 标注 |
| 页码错乱 | 以 `pdf-render-tool` 实际页码为准，记录映射 |
| 超过预算（64 次模型请求/900s） | 尽早保存部分结果到 `/app/output`，`status=partial`，在 `change_records` 记录进度 |

## 8. 最小调用示例（示例，非正式答案）

输入 `/input/task.md`：解析 `paper.pdf` 的正文与所有表格，输出 Markdown 与结构化 JSON。

示意 `result.json`（节选，标注为示例）：

```json
{
  "case_id": "example-case-001",
  "status": "success",
  "document": {
    "title": "Example Title",
    "sections": [{"level":1,"number":"1","heading":"Introduction","content":"Example body text.","sources":[{"page":1,"region":"左栏"}]}]
  },
  "sources": [{"id":"src-1","type":"region","page":1,"region":"左栏","quote":"Example body text."}],
  "uncertainty": [],
  "change_records": [{"at":"2026-01-01T00:00:00Z","action":"解析完成","reason":"示例"}]
}
```

## 9. 限制与维护

- 本 Skill 聚焦**单篇论文**的结构化解析，不负责跨文档检索或语义理解。
- 极端版式（复杂广告版、异形分栏）可能降低还原精度，此时以"如实标注不确定"优先于"强行补齐"。
- 复用：`sections/tables/formulas` 的 JSON 结构可作为后续翻译、笔记、图谱任务的输入。

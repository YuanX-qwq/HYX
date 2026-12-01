---
name: latex-writer-compiler
description: LaTeX 写作与编译 Skill：组织源码结构、修正公式/表格/引用/模板问题，定位编译错误到文件与行号并闭环修复，交付可编译、可维护、可复现的 .tex 源码。
---

# LaTeX 写作与编译 Skill（写作13）

## 1. 用途与适用条件

围绕 LaTeX 工程，完成**写作、修改与编译**，交付能按指定模板与 TeX 发行版编译通过、可继续编辑的源码。

- **触发**：任务要求"写 LaTeX / 改公式表格 / 修编译错误 / 适配模板 / 可重复构建"。
- **不触发**：纯文本润色（若源码内含自然语言，润色时须保持 LaTeX 语法）。
- **核心目标（四字诀）**：编译得通、改得对、交得可用、复现得了。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径。
2. 读 `/input/task.md`：确认目标模板、TeX 发行版/编译命令、改动点与必填项。
3. 读**实际 .tex 工程**：主文件、子文件、`.bib`、`.cls`/`.sty`、图片资源；识别主文件与依赖。

## 3. 源码结构与宏包

- 主文件/子文件划分清晰；导言区组织合理；宏包加载顺序正确；命令与环境用法正确。
- 减少"加一个宏包坏另一处"的连锁问题：改动前记录现有宏包，改动后回归编译。

## 4. 编译闭环（"编译得通" + "复现得了"）

1. 确定编译命令与轮次：优先 `latexmk -pdf -interaction=nonstopmode`（自动处理多遍）；无 latexmk 时用 `xelatex/pdflatex` 跑 `bibtex` + 两遍 xelatex。
2. **定位到文件、行号与根因**，不停在第一条错误信息上：区分"真正的错误"与"级联警告"。
3. 修复后重新编译到收敛；记录编译命令、轮次、TeX 发行版、宏包与字体依赖，使他人可复现同一产物。
4. 若环境缺宏包/字体：记录缺失项，尝试局部替代或标注 `[缺宏包/字体]`，不伪造安装成功。

## 5. 公式、表格、引用、模板（"改得对"）

- **公式**：多行对齐、编号与引用、符号上下标、单位与变量正斜体、定理/证明环境；公式含义与正文一致。
- **表格与浮动体**：宽表跨页、列宽与对齐、合并单元格、图表标题与位置约束、三线表样式；避免靠缩放掩盖溢出。
- **引用与参考文献**：`\cite`/`\ref` 解析与编号、`.bib` 条目与正文对应、样式与排序、多遍编译收敛。
- **模板适配**：期刊/会议/学位论文模板的版式约束、必填项与文件结构；迁入模板后保持版式合规。

## 6. result.json 输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "main_tex": "<主文件相对路径>",
  "compile": {"command":"latexmk -pdf -interaction=nonstopmode main.tex","passes":2,"success":true,"pdf_path":"main.pdf","tex_distribution":"TeX Live 2024","errors_resolved":[],"warnings":[]},
  "changes": [{"id":"c1","file":"main.tex","line":12,"original":"...","revised":"...","type":"formula|table|citation|template|structure|error","reason":"..."}],
  "reproducibility": {"commands":["..."],"packages":["..."],"fonts":["..."],"notes":"..."},
  "verification": {"compiles":"passed|issues","correctness":"passed|issues","deliverable_source":"passed|issues","reproducible":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","file":"main.tex","line":12,"quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 交付的源码（`.tex`、`.bib`、模板文件）与编译产物 `main.pdf`（及必要 PNG 预览）写入 `/app/output/`。**不把 PDF/截图当作唯一结果**——源码必须可继续编辑。

## 7. 异常与边界

| 情况 | 处置 |
|---|---|
| 缺宏包/缺字体 | 记录缺失项，尝试替代或标注，不伪造成功 |
| 报错级联 | 定位根因（首个真实错误），逐一修复 |
| 模板类文件缺失 | 标注 `[缺 .cls/.sty]`，`status=partial` |
| 权限不足 | 记录可写范围，说明限制 |
| 编译超时 | 先交付可编译部分，记录未完成项 |

## 8. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-latex-01",
  "status": "success",
  "compile": {"command":"pdflatex main.tex","success":true,"pdf_path":"main.pdf"},
  "changes": [{"id":"c1","file":"main.tex","line":12,"original":"\\cite{missing}","revised":"\\cite{real}","type":"citation","reason":"引用键不存在"}]
}
```

## 9. 限制与维护

- 可复现性依赖目标 TeX 发行版与宏包版本；跨发行版差异以记录为准，不保证逐字节一致。
- 错误分类、修复策略与编译验证闭环可复用。

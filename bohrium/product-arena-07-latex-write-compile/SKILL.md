---
name: latex-write-compile
description: "Repair, finish and rebuild a LaTeX manuscript so it compiles in the given template with the given engine: locate the real project structure, add missing packages, fix undefined refs/eqrefs and BibTeX keys, restructure over-wide or scaled tables into tabularx/booktabs instead of shrinking them, normalise float placement, run the multi-pass build (pdflatex/xelatex/lualatex + bibtex/biber) until cross-references converge, and deliver editable sources plus a real PDF, a PNG preview and a reproducible build record with file:line:cause:fix for every reported error."
---

# 写作13｜LaTeX 写作与编译

对一份真实 LaTeX 工程做「编译得通、改得对、交得可用、复现得了」的修复与交付。所有诊断来自真实编译日志，所有改动先写成补丁再落盘，产物为**可继续编辑的源码 + 真实 PDF/PNG + 构建记录**。

## 何时使用

- 稿件编译不过、报错停在第一条、或交叉引用/文献不收敛；
- 宽表溢出、用 `\resizebox`/`\scalebox` 硬压、浮动体跑丢；
- 公式编号与 `\eqref` 不一致、`\label` 重复或悬空；
- 要迁入期刊/会议模板并补齐必填项；
- 要把一份工程交付成别人能复现的构建（引擎、宏包/字体版本、轮次、命令）。

不适用：单纯润色文字而不涉及源码；凭空生成论文结论。

## 输入 / 输出

- 输入：`/input/case.json`（含 `case_id`、`project_root`、`template.required_fields`、`constraints.engine/max_passes/textwidth_pt/overfull_tolerance_pt`）与 `task.md`。
- 输出：`/app/output/` 下 `result.json`（契约见 `resources/output_contract.json`）、`main.pdf`、`preview-1.png`、`main.log`、`patches.json`、`project/`（修好的源码树）。

## 一次调用跑完（推荐）

```bash
python3 scripts/latexkit.py run --case /input/case.json --out /app/output
```

它依次做：定位工程 → 结构扫描 → 静态诊断 → 安全补丁 → 表格重构 → 真实多轮编译（含 bibtex/biber）→ 复核 → 写 `result.json`。工程被复制到 `/app/work/build`，**原始输入不被修改**。

分步（需要人工介入或只想诊断时）：

```bash
python3 scripts/latexkit.py scan    --project <dir>            # 主文件/子文件/导言区宏包
python3 scripts/latexkit.py lint    --project <dir> --case case.json
python3 scripts/latexkit.py build   --project <dir> --engine pdflatex --max-passes 3
python3 scripts/latexkit.py repair  --project <dir> --case case.json
python3 scripts/latexkit.py check   --project <dir> --case case.json   # 模板必填项 + 版本
python3 scripts/latexkit.py version --project <dir> --engine pdflatex
```

## 诊断与修复口径

| 代码 | 触发 | 处理 |
|-|-|-|
| `PKG_MISSING` | 正文用了 `\toprule`/`align`/`tabularx` 等但宏包未加载 | 自动在导言区补 `\usepackage`，注释写明证据行 |
| `REF_UNDEFINED` | `\ref`/`\eqref` 无对应 `\label` | 有 ≥0.86 相似标签则改名；否则报 `uncertainty` |
| `REF_DUP_LABEL` | 同一 key 多次 `\label` | 只报告，给出两处位置 |
| `CITE_UNDEFINED` | cite key 不在 `.bib` | 相似 key 自动替换；否则报缺口 |
| `TABLE_SCALED` | `\resizebox`/`\scalebox` | 改 `tabularx{\textwidth}` + `X` 列并去掉缩放盒 |
| `TABLE_WIDE` | ≥6 列定宽 tabular | 同上；数字列保留 `r` |
| `FLOAT_PLACEMENT` | `[h]`/`[H]` | 改 `[tbp]` |
| `FLOAT_NOT_REFERENCED` | 图表无 `\ref` | 报告，写入 `uncertainty` |
| `EQ_NO_LABEL` / `EQ_MULTILINE` | 编号公式无 label、equation 内换行 | 报告并给改法 |
| `TEMPLATE_FIELD_MISSING` | 模板必填项缺失 | 报告，`template_compliance.missing` |

编译循环：`pdflatex → bibtex/biber → pdflatex → pdflatex`，直到 `Rerun`、undefined ref/cite 消失或达到 `max_passes`；同一诊断重复出现即停（不空转）。每条错误带 `file:line:cause:fix`，缺失宏包/环境会按命令→宏包表自动补装并重编。

## 复现记录

`result.json.results.reproduction_notes` 写：引擎首行版本（如 `pdfTeX 3.141592653-2.6-1.40.28 (TeX Live 2025)`）、每个宏包的 `ProvidesPackage` 版本与 `kpsewhich` 路径、日志中实际加载的字体文件、完整命令与轮次。别人照此应得同一 PDF。

## 边界与失败处理

- 无 TeX 发行版：`build.status=engine_unavailable`，如实记录，不伪造成功；源码补丁仍然交付。
- 宏包/字体缺失且无法安装：记 `uncertainty`，状态降为 `partial`，给出 `tlmgr install` 命令。
- 只能静态判断的语义问题（重复 label、未引用图表、模板语义字段）：只报告，不猜。
- 尺寸约束：≤50 个 UTF-8 文本文件、单文件 ≤500 KB、总计 ≤2 MB，无符号链接。

## 自检

```bash
python3 tests/selftest.py     # 在临时目录里复制示例工程，跑完整流程并断言 6 条性质
```

## 资源

- `scripts/latexkit.py` — 唯一运行依赖，仅标准库，调用系统 `pdflatex/xelatex/lualatex/latexmk/bibtex/biber/kpsewhich`。
- `src/run_demo.py` — 一键复现示例运行，产物写 `execution/results/demo/` 与 `execution/run.log`。
- `resources/output_contract.json` — `result.json` 字段与示例。
- `resources/checklist.md` — 交稿前逐项核对单。
- `examples/` — 一份真实可编译的示例工程（含 6 处故意缺陷）与示例结果，均标注 EXAMPLE。


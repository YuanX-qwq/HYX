# Task · LaTeX 写作与编译（EXAMPLE ONLY）

> 示例任务书，用于演示输入形状与验收口径；不是任何正式案例的答案。

## 1. 背景

`examples/demo/draft/` 是一篇投稿论文的 LaTeX 源码（`main.tex` + `sections/*.tex` + `refs.bib`），当前**编译不过**：有未加载的宏包、悬空的 `\ref`、8 列宽表被 `\resizebox` 硬压，浮动体用 `[h]`。目标是在 `pdflatex` 下把它修到可交付。

## 2. 要求

1. 编译在 `pdflatex` 下 **≤3 遍**成功（含 bibtex），日志无 `Rerun`、无 undefined reference/citation。
2. 每个 `\ref`/`\eqref` 有唯一 `\label`；编号公式有用 `\label`，正文用 `\eqref`。
3. 宽表改 `tabularx` + `X` 或 `p{}` 折行，booktabs 三线表；**禁止** `\resizebox`/`\scalebox` 掩盖溢出。
4. 浮动体 `[tbp]`，图表都在正文被引用；无 `Overfull \hbox` > 5pt。
5. 模板必填项齐全：title、author、abstract、keywords、bibliography。
6. 交付：可编辑源码树 + 真实 PDF + 首页 PNG + 构建记录（发行版、宏包/字体版本、引擎、轮次、命令）。

## 3. 验收与证据

- `result.json` 中 `results.build.errors` 必须来自真实 `main.log`，每条给 `file/line/cause/fix`。
- 每条自动改动在 `patches.json` 有 `reason` 与 `evidence`（原始 log 行或源码行）。
- 无法自动判定的项写入 `uncertainty`，不得伪造编译成功。

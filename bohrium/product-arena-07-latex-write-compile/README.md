# latex-write-compile

一个可被 Agent 调用的 LaTeX 修复与交付 Skill：给一份编译不过的投稿源码，产出**能在指定模板/引擎下多遍编译收敛**的可编辑源码，并附真实 PDF、PNG 预览和可复现的构建记录。

## 它解决什么

稿件交给期刊/会议前最常见的四类失败：

1. **编译不过**：缺宏包、环境未定义、`Missing $`、`Extra alignment tab`，日志只报第一条，后面全是级联噪声。
2. **改得不对**：公式无 `\label`、`\ref` 悬空、cite key 与 `.bib` 不匹配、编号重复。
3. **交得不可用**：宽表用 `\resizebox` 硬压、图表不引用、只交 PDF 不交源码。
4. **复现不了**：说不清 TeX 发行版、宏包与字体版本、编译轮次。

## 快速开始

```bash
python3 scripts/latexkit.py run --case /input/case.json --out /app/output
cat /app/output/result.json
```

依赖：Python 3.9+（仅标准库）、系统里的 TeX 发行版（TeX Live / MiKTeX，提供 `pdflatex`、`bibtex`、`kpsewhich`；xelatex/lualatex/latexmk/biber 可选）。渲染 PNG 时优先用 PyMuPDF，缺失则回退 `pdftoppm`。

## 目录

```
SKILL.md                 触发条件、流程、契约、边界
scripts/latexkit.py      扫描 / 诊断 / 编译 / 补丁 / 序列化（单文件，无第三方依赖）
resources/               result.json 契约、交稿核对单
examples/demo/           真实可编译的示例工程（含 6 处故意缺陷）+ case.json
examples/evidence/       修复前/后的真实 log、PDF、预览
src/run_demo.py          一键复现示例运行（写 execution/）
execution/               该次运行的 result.json、patches、日志
tests/selftest.py        22 项性质检查（跑真实编译）
```

## 处理链路

```
定位主文件 → 解析 \input 树 → 静态诊断（宏包/ref/cite/表格/浮动体/模板）
   → 安全补丁（补宏包、ref·cite 近似键修正、[h]→[tbp]）
   → 表格重构（tabular → tabularx + X，去掉 resizebox 外壳）
   → pdflatex → bibtex/biber → pdflatex ×2（到收敛或轮次上限）
   → 复核（overfull ≤ 阈值、无 undefined、模板必填）→ result.json
```

每条诊断都带 `file / line / cause / fix`；每条自动改动先写进 `patches.json`（含 `find/replace/reason/evidence`）再落盘，因此可审阅、可回滚、可复现。原始输入目录不被修改，工作在 `/app/work/build`。

## 示例（示例数据，非正式案例成绩）

`examples/demo` 是一篇 2 页短文，故意埋了 6 处缺陷：缺 `amsmath`/`booktabs`/`tabularx`、`\ref{sec:methods}` 拼错、8 列宽表套 `\resizebox`、浮动体 `[h]`、公式引用不完整。

| | 修复前 | 修复后 |
|-|-|-|
| 首轮编译 | 16 条错误（`Environment align undefined` 之后全部级联） | 0 条 |
| `\resizebox` | 1 处，表格横向溢出 | 0，改 `tabularx` + `X` |
| undefined ref/cite | 有 | 0 |
| 轮次 | 未收敛 | 3 遍（含 bibtex） |
| 产物 | 无 | 3 页 PDF + 首页 PNG + 源码树 + 构建记录 |

`tests/selftest.py` 在临时目录复现上述过程并断言 22 条性质，含**幂等性**（对已修好的树再跑一次，补丁数为 0）。

## 适用范围与限制

- 覆盖 article/会议/期刊类 `.tex` 工程；学位论文模板（`\chapter`、cls 私有宏）可用，但模板私有必填项只在 `case.json.template.required_fields` 中声明时检查。
- 表格重构是**确定性**的：≥6 列定宽 `tabular` 或任何 `\resizebox` 包裹的表格转 `tabularx`；嵌套表格、`longtable` 跨页表只报告不自动改。
- 语义级问题（重复 `\label`、未被引用的图表、模板语义字段）只报告，写入 `uncertainty`，不猜作者意图。
- 缺宏包/缺字体无法安装时，`build.status` 如实降级为 `partial` 并给出 `tlmgr install` 命令，不伪造成功。

## 来源

`scripts/latexkit.py` 为本题原创实现；示例论文为合成的演示稿，数字仅用于演示表格排版，不代表任何真实实验结果。


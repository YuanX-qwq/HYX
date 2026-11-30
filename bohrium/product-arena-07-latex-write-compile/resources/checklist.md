# 交稿前核对单

按顺序过一遍；每项都能在 `result.json` 或 `output/` 里找到对应证据。

## 编译

- [ ] `main.pdf` 存在，页数与 `result.json.results.build.pages` 一致
- [ ] `main.log` 里没有 `! LaTeX Error`、`Undefined control sequence`、`File ... not found`
- [ ] 没有 `Rerun to get cross-references right` / `There were undefined references|citations`
- [ ] 编译轮次 ≤ `constraints.max_passes`，且 `reproduction_notes.commands` 与实际命令一致
- [ ] 同一工程连续跑两次，`patches.json.applied` 第二次为空（幂等）

## 改得对

- [ ] 每个 `\ref`/`\eqref` 都有唯一 `\label`，编号连续，无 multiply defined
- [ ] 每个 `\cite` 在 `.bib` 中存在，参考文献样式与模板一致
- [ ] 编号公式有用 `\label`，正文用 `\eqref`
- [ ] 表格为 booktabs 三线表，列宽用 `X`/`p{}` 折行，**没有** `\resizebox`/`\scalebox`
- [ ] 无 `Overfull \hbox` > `overfull_tolerance_pt`；宽表未靠缩放掩盖
- [ ] 图表都被正文引用，浮动体用 `[tbp]`

## 交得可用

- [ ] `output/project/` 是可继续编辑的源码树（主文件 + 子文件 + bib）
- [ ] `preview-1.png` 是从 `main.pdf` 真实渲染的首页，不是截图拼贴
- [ ] `patches.json` 每条都有 `find/replace/reason/evidence`

## 复现

- [ ] `reproduction_notes.distro` 是引擎首行版本（不是 "TeX Live" 这类泛称）
- [ ] 宏包版本来自 `ProvidesPackage`，字体来自日志实际加载的文件
- [ ] 记录引擎、轮次与完整命令；别人照此能得同一 PDF

## 诚实性

- [ ] 无法自动判定的项在 `uncertainty` 里，带 `reason` 与 `action_required`
- [ ] 未编造编译成功、日志片段、测试成绩或文献内容

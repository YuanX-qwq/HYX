# result.json 字段字典

顶层：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `case_id` | string | 来自 `case.json`，原样回传 |
| `task_id` | string | 缺省 `writing-09-method-experiments` |
| `status` | enum | `success` / `partial` / `refused` / `failed` |
| `results.draft` | object | 成稿路径、语言、节列表、字数；`refused` 时为 `null` |
| `results.elements` | object | 六类要素的结构化抽取结果 |
| `results.coverage` | object | 每类要素的数量（`steps` 步数、`setup_fields` 已填字段数等） |
| `results.counts` | object | 计数：材料数、参数记录数、去重参数数、证据条数、缺口分级、冲突数、字数 |
| `results.alignment` | object | 正文与参数表对齐的校验口径 |
| `results.checks` | array | 全部检查记录（`code`、`severity`、`detail`、`item`、`source`、`line`） |
| `sources` | array | `id`、`path`、`kind`、`sha256`、`chars` |
| `evidence` | array | `[E#]` 解析表：`id`、`source`、`line`、`quote`、`kind` |
| `gaps` | array | 缺口：`code`、`severity`、`item`、`why`、`question`、`source`、`line` |
| `conflicts` | array | `param`、`a{value,source,line}`、`b{value,source,line}` |
| `uncertainty` | array | 从 `gaps` 中取 high/medium 的简表 |
| `changes` | array | 本次做了什么（生成而非改写），以及依据 |
| `artifacts` | array | 产出的文件路径与类型 |
| `metadata` | object | 工具名、版本、生成时间、输出目录 |

`results.elements`：

| 字段 | 内容 |
| --- | --- |
| `steps` | `[{name, inputs, outputs, source, line}]`，按代码出现顺序 |
| `setup` | `{key: {value, source, line}}`，键如 `hardware.gpu`、`version.pytorch`、`seed`、`repetitions` |
| `parameters` | `[{name(canonical), raw_name, value, unit, scope, source, line}]`，一条记录一行，不合并 |
| `datasets` | `{name/version/size/split/preprocessing/usage/access: {value, source, line}}` |
| `baselines` | `[{name, metric, value, budget, source, line}]` |
| `reproducibility` | `{commands[], seed, repetitions}` |
| `limitations` | `[{text, source, line}]`，只收作者写过的 |
| `metrics` | `[{name, value, source, line}]`，日志里报告的指标 |

不变式（selftest 逐条断言）：

1. 每个 `evidence.line` 落在对应文件的行数范围内，`quote` 与那一行一致；
2. 正文里每个 `[E#]` 都能在 `evidence` 找到；
3. 正文里出现的每个数字都带 `[E#]` 或 `[D#]`（表 1 的行、标题编号、`表 1`/`第 7 节` 这类引用除外）；
4. `params.csv` 行数等于 `results.elements.parameters` 长度，每行都有来源；
5. 参数取值能在其来源文件中找到；
6. 冲突必须出现在 `conflicts` 里，而不是被静默择一；
7. 两次运行的 `methods_experiments.md` 与 `params.csv` 字节级相同；
8. 空材料目录返回 `refused` 且不写成稿。

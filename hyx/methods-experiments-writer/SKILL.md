---
name: methods-experiments-writer
description: 方法与实验章节写作 Skill：从代码/配置/日志/数据说明抽取要素，整理成步骤、设置、参数、数据集、对照、复现与限制六类齐全的章节，正文数值与来源一一对齐，缺口显式标注。
---

# 方法与实验章节写作 Skill（写作09）

## 1. 用途与适用条件

把散落的实验材料（代码、配置、日志、数据说明）整理成**可执行、可复现**的方法与实验章节，参数与条件与来源一致，缺口显式标出。

- **触发**：任务要求"写方法章节 / 写实验设置 / 整理参数表 / 补实验细节"。
- **不触发**：引言写作、参考文献管理、纯润色。
- **核心目标（四字诀）**：写得全、写得准、做得着、说得住。

## 2. 输入读取（每次必做）

1. 读 `/input/case.json`：`case_id`、`output_contract` 全部字段、材料路径。
2. 读 `/input/task.md`：确认章节范围、目标体裁、需要的六类要素。
3. 读**实际材料**：配置文件、实验日志、代码（若提供）、数据说明。**数值以配置文件/日志/代码为准，不凭段落顺畅而补数**。

## 3. 六类要素抽取与对齐

### 3.1 方法步骤（"写得全"）
- 把零散实验记录整理成**有序、可执行**步骤：每步写输入、操作、输出、判断条件；不把多步压成一句。

### 3.2 实验设置
- 分开描述训练/验证/测试流程；写清硬件、软件版本、运行环境、随机种子、重复次数；避免条件串台。

### 3.3 参数与来源（"写得准"）
- 参数表含：名称、取值、单位、作用对象、来源（配置文件/日志/作者确认）。
- 正文数值与参数表**对齐**；来源缺失的参数标 `[来源缺失]`，不编。

### 3.4 数据集与划分
- 写清数据集名称、版本、规模、预处理、划分比例与随机方式、各子集用途；避免版本含混导致复现失败。

### 3.5 对照实验
- 写清基线对象及版本、对照条件是否同预算、评价指标与统计方式，使"与基线比较"成为**可比结论**而非断言。

### 3.6 可复现性与限制条件
- 给出复现清单：代码版本、环境、命令、数据获取方式。
- 限制条件落到**具体失效场景**与适用范围，不写套话。

## 4. 结果输出规范

写 `/app/output/result.json`，`output_contract` 字段原样透传：

```json
{
  "case_id": "<case.json 原值>",
  "status": "success | partial | unable | refused",
  "status_detail": "<说明>",
  "<output_contract 字段>": "<对应结果>",
  "methods_text": "<方法章节正文>",
  "experiments_text": "<实验章节正文>",
  "steps": [{"step_id":1,"input":"...","action":"...","output":"...","condition":"...","sources":[{"file":"config.yaml","key":"..."}]}],
  "parameters": [{"name":"learning_rate","value":"1e-4","unit":"","applies_to":"...","source":"config.yaml","sources":[{"file":"config.yaml","line":12}]}],
  "datasets": [{"name":"...","version":"...","size":"...","preprocessing":"...","split":"...","usage":"...","sources":[...]}],
  "baselines": [{"name":"...","version":"...","comparable":"yes|no|unknown","metric":"...","sources":[...]}],
  "reproducibility": {"environment":"...","seed":"...","commands":["..."],"data_access":"...","missing":["..."]},
  "limitations": [{"scope":"具体失效场景","note":"..."}],
  "verification": {"completeness":"passed|issues","value_accuracy":"passed|issues","reproducibility":"passed|issues","gap_flagged":"passed|issues","pending_items":["..."]},
  "sources": [{"id":"src-1","file":"config.yaml","key":"...","quote":"..."}],
  "uncertainty": [{"item":"...","level":"low|medium|high","reason":"..."}],
  "change_records": [{"at":"<ISO>","action":"...","reason":"..."}]
}
```

- 章节成稿另存为 `methods.md`（或 `.tex`）到 `/app/output/`。

## 5. 异常与边界

| 情况 | 处置 |
|---|---|
| 材料缺失 | 标 `[材料缺失: 字段]`，写入 `uncertainty`，不补数 |
| 配置冲突 | 记录冲突来源，标 `[冲突]`，请求人工确认 |
| 参数无来源 | 标 `[来源缺失]`，不写入正文作事实 |
| 数据集版本不明 | 保留已知信息，`uncertainty` 说明 |
| 权限不足/文件不可读 | `status=partial`，写明可读范围 |

## 6. 最小调用示例（示例，非正式答案）

```json
{
  "case_id": "example-methods-01",
  "status": "success",
  "parameters": [{"name":"learning_rate","value":"1e-4","source":"config.yaml"}],
  "steps": [{"step_id":1,"action":"Example step"}]
}
```

## 7. 限制与维护

- 本 Skill 只从给定材料抽取，不发明实验细节；材料外数值一律标注为缺失。
- 参数表模板、复现清单、追问清单可复用；按领域扩展字段。

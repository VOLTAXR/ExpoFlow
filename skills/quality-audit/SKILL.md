---
name: quality-audit
description: 项目成果质量审核 Skill。按九项标准审核（数据真实性、来源可追溯性、数据时效性、统计口径一致性、计算准确性、逻辑完整性、策划可行性、文件完整性、文档排版质量），不通过时返回对应阶段返修。当用户要"审一下这份方案""检查有没有问题""能不能交付"时使用。审核不通过不得归档。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: quality_audit
  hard_restriction: 审核不通过必须返修，不得归档
---

# ExpoFlow · 质量审核

## 何时用

- 交付前的最后一道关
- 怀疑数据或计算有问题
- 归档前必须执行

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 项目 ID | 是 | 读取全部阶段产物 |
| 严重度阈值 | 否 | 默认 major 阻断、minor 仅记录 |

读取来源：`sources.json`、`05-数据测算/model.json`、`06-展会策划/plan.json`、
`07-交付文件/`、`08-质量审核/`（自身输出）。

## 九项审核标准

| # | 审核项 | 检查内容 | 失败返回阶段 |
|---|---|---|---|
| 1 | 数据真实性 | 有无无来源数据；模型预测是否被误标为历史数据 | collect |
| 2 | 来源可追溯性 | 每条数据是否有合法 http(s) 链接 | collect |
| 3 | 数据时效性 | 是否使用过期数据当当前数据 | collect |
| 4 | 统计口径一致性 | 是否说明口径（常住/户籍、含/不含批发等） | collect |
| 5 | 计算准确性 | **独立复算**与模型结果是否一致；会计恒等式是否成立 | financial_model |
| 6 | 逻辑完整性 | 各阶段产物是否齐全，链路是否断开 | init |
| 7 | 策划可行性 | 设备表述是否合规；容量是否超载 | planning |
| 8 | 文件完整性 | 三件套是否都生成 | deliver |
| 9 | 文档排版质量 | 文件能否解析；公式数量是否足够；页数是否合理 | deliver |

## 执行

```bash
python -m expoflow stage quality_audit <project>
```

输出 `08-质量审核/audit_report.json` 与 `.md`。

## 关键：独立复算

第 5 项不是读 `model.json` 里已有的结果，而是**重新跑一遍模型再比对**：

```python
res = M.run_model(model["params"])   # 重新计算
for s in res["scenarios"]:
    compare(s, model["scenarios"][s.key])   # 差异 > 1 元即失败
```

同时验证会计恒等式：

- 门票 + 周边 + 增值 + 赞助 = 收入合计
- 固定成本 + 变动成本 = 成本合计
- 收入合计 − 成本合计 = 税前利润

这一步能抓出"手改过数字"或"模型代码被改坏"的情况。

## 严重度分级

| 级别 | 含义 | 是否阻断 |
|---|---|---|
| `major` | 影响结论正确性 | 阻断，必须返修 |
| `minor` | 影响规范性 | 不阻断，建议改进 |

当前 major：1,2,3,5,6,7,8
minor：4,9

## 返修流程

审核失败时：

```bash
python -m expoflow reset <stage> <project>   # 重置该阶段及下游
python -m expoflow stage <stage> <project> --force
python -m expoflow stage quality_audit <project> --force
```

**禁止**：跳过失败项直接归档；调松阈值让检查通过。

## 输出

```json
{
  "result": "pass | fail",
  "passed": 8,
  "failed": 1,
  "blocking": ["计算准确性"],
  "fix_targets": ["financial_model"],
  "checks": [
    {"item": "数据真实性", "passed": true, "severity": "none", "detail": "...", "fix_stage": null}
  ]
}
```

## 验收标准

1. 九项全覆盖，不能只查其中几项
2. 计算准确性必须独立复算，不能读已有结果
3. 失败项必须给出 `fix_stage`
4. 结论只能是 `pass` 或 `fail`，不能"基本通过"
5. 失败时归档被硬性拒绝

## 常见误用

| 误用 | 问题 |
|---|---|
| 只跑审核不看报告 | 不知道具体哪项失败 |
| 失败后改 audit 逻辑 | 掩盖问题 |
| 把 minor 也当阻断 | 过度阻塞 |
| 用审核代替人工验收 | 审核只管合规，不管方向对不对 |

## 与人工验收的边界

审核能抓：
- 数据有没有来源
- 算得对不对
- 文件齐不齐
- 排版规不规范

审核不能抓：
- 策划方向是否符合公司战略
- 定价是否符合同类市场
- 商场是否真的愿意合作

后者必须人工判断。

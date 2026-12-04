---
name: data-ledger
description: 数据台账与来源追溯 Skill。用于登记、查询、去重、标注时效与验证状态，确保每条数据可追溯到原始链接。当用户要"看数据从哪来""查台账""数据对不对得上""为什么这个数是空的"时使用。缺失数据不得自动填充。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: clean, cross_validate
  hard_restriction: 缺失值必须留空，禁止填 0 或估算值
---

# ExpoFlow · 数据台账

## 何时用

- 需要核查某个数字的来源
- 需要确认数据是否过期
- 需要看哪些指标还没采到
- 发现两个来源数字不一致

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 项目 ID | 是 | 定位 sources.json |
| 指标名 | 否 | 查询/缺失检查用 |
| 数据条目 | 否 | 写入时提供，须满足 13 字段契约 |

## 数据契约

每条数据必须包含 13 个字段，缺一即拒收：

| 字段 | 说明 | 缺失处理 |
|---|---|---|
| `data_id` | D + 6 位序号 | 自动生成 |
| `metric` | 指标名称 | **拒收** |
| `value` | 数值 | 允许 `null`（表示缺失） |
| `unit` | 计量单位 | 允许 `null` 但会标记 |
| `region` | 统计地区 | **拒收** |
| `period` | 统计周期 | 允许 `null`，标记"未标注" |
| `source_name` | 来源机构 | **拒收** |
| `source_url` | 原始链接 | **拒收**（必须 http/https） |
| `publish_date` | 发布日期 | 允许 `null`，时效判为 unknown |
| `collected_at` | 采集日期 | 自动生成 |
| `caliber` | 统计口径 | 允许 `null`，审核时扣分 |
| `category` | 数据分类 | **拒收**（必须枚举） |
| `verify_status` | 验证状态 | **拒收**（必须枚举） |

## 数据分类（固定枚举）

| id | 中文 | 信任权重 | 何时用 |
|---|---|---|---|
| `official_statistics` | 官方统计 | 0.95 | 统计部门发布 |
| `enterprise_disclosure` | 企业公开披露 | 0.85 | 企业自主公开 |
| `third_party_research` | 第三方研究 | 0.65 | 行业机构报告 |
| `user_provided` | 用户提供 | 0.60 | 委托方/商场提供 |
| `model_estimate` | 模型预测 | 0.30 | 本系统测算，**不可当历史** |
| `unverified` | 未验证信息 | 0.10 | 单一来源未核验 |

## 验证状态

| 状态 | 含义 |
|---|---|
| `unverified` | 未验证 |
| `single_source` | 单一来源 |
| `cross_verified` | 已交叉验证（≥2 来源且差异 <5%） |
| `official_confirmed` | 官方来源且已交叉验证 |
| `conflicted` | 多来源冲突，需人工判定 |

## 时效判定

按配置的月数阈值自动判定：

| 状态 | 含义 | 能否当当前数据 |
|---|---|---|
| `fresh` | 期内 | 可以 |
| `aging` | 超过阈值但未到 1.5 倍 | 谨慎，需说明 |
| `stale` | 超过 1.5 倍阈值 | **不可以** |
| `unknown` | 无发布日期 | 需复核 |

阈值（`config/expoflow.yaml`）：

```yaml
freshness:
  population_months: 24    # 人口数据更新慢
  gdp_months: 15
  income_months: 15
  consumption_months: 15
  mall_operation_months: 12
  event_case_months: 30
  robot_product_months: 12
  default_months: 18
```

## 操作

### 查看台账

```bash
python -m expoflow ledger <project>
```

输出统计 + 全部条目：

```json
{
  "stats": {
    "total": 16,
    "null_values": 0,
    "by_category": {"official_statistics": 16},
    "by_verify_status": {"cross_verified": 8, "conflicted": 3},
    "by_freshness": {"unknown": 16}
  }
}
```

### 查缺失

```bash
python -m expoflow missing <project>
python -m expoflow missing <project> --metrics "商场日均客流,建筑面积"
```

### 去重

自动。按 `(metric, region, period, value, unit)` 生成内容指纹。
重复写入返回既有记录，`is_new=false`，总数不变。

### 交叉验证

```bash
python -m expoflow stage cross_validate <project>
```

同指标多来源差异 >5% 标记 `conflicted`。

**不取平均值。** 冲突值交人工判断哪个可信。

## 输出

| 产物 | 位置 |
|---|---|
| 台账 | `projects/<pid>/sources.json` |
| 缺失清单 | `01-原始数据/missing.json` |
| 交叉验证报告 | `02-市场调研/cross_validate.json` |

## 验收标准

1. 所有条目有合法 http(s) 链接
2. `value` 缺失时为 `null`，**绝不填 0**
3. 分类与验证状态取自枚举，无自创值
4. 去重后同指标同周期同值只有一条
5. `conflicted` 条目在报告中明确标注需复核
6. `stale` 数据不得进入正式结论

## 常见错误

| 错误 | 后果 |
|---|---|
| 把缺失填 0 | 测算把 0 当真实值，结论全错 |
| 把预测标成 official_statistics | 报告失去可信度 |
| 同一指标两个值都留着不标冲突 | 报告自相矛盾 |
| 用旧数据不标时效 | 决策基于过期信息 |
| 口径不写明 | 不同口径数据混算 |

## 为什么这么严格

展会策划的数据要进入商业决策，也要对外交付。
一条没有来源的数字，在客户提问时无法回答，在复盘时无法修正。
台账的存在就是让每个数字都能被追问到底。

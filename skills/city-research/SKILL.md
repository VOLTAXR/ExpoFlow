---
name: city-research
description: 城市市场调研 Skill。用于采集城市人口、地区生产总值、居民收入、消费水平、年龄结构、文旅市场、科技产业、亲子消费市场等指标，并强制记录来源、口径、发布日期与采集日期。当用户要"查某城市的经济数据""做城市基本面调研""补城市统计数据"时使用。数据缺失时必须显式报告，不得自动填充。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: collect, clean, cross_validate
---

# ExpoFlow · 城市市场调研

## 何时用

- 新城市项目启动，需要城市基本面
- 已有数据过期，需要更新
- 交叉验证时发现指标冲突，需要第二来源

## 数据源优先级

1. **官方统计**（权重最高）：国家统计局、地方统计局、统计年鉴、国民经济和社会发展统计公报
2. **政府公开**：地方政府官网、商务主管部门
3. **第三方研究**：行业协会、研究机构报告
4. 其余来源仅在无官方数据时使用，且分类必须如实标注

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 城市 | 是 | 用于匹配已登记的数据源 |
| 项目 ID | 是 | 数据写入该项目的 sources.json |
| 指标范围 | 否 | 缺省用标准集合 |

标准指标集合：

```
年末常住人口 / 地区生产总值 / 人均地区生产总值 /
居民人均可支配收入 / 社会消费品零售总额 /
接待游客 / 旅游总收入 / 规模以上工业总产值
```

## 执行规范

### 1. 检查城市是否已登记数据源

```bash
python -m expoflow research probe
```

若目标城市未登记，需先在 `core/expoflow/sources.py` 登记**已验证可访问**的官方入口。
禁止登记未验证链接，禁止用其它城市数据顶替。

### 2. 采集

```bash
python -m expoflow collect <project>
```

内部流程：
- 经 Research Router 选择后端（Agent 原生 → Ego Lite → 抓取 → 本地资料）
- 原文落盘 `01-原始数据/*.txt`
- 记录每个源的 backend、耗时、失败原因

### 3. 抽取入库

```bash
python -m expoflow stage clean <project>
```

数值抽取只认页面原文中的明确表述，抽不到即记为缺失。

### 4. 交叉验证

```bash
python -m expoflow stage cross_validate <project>
```

同指标多来源差异 > 5% 标记 `conflicted`，交人工判定。
**禁止**对冲突值取平均。

### 5. 查缺失

```bash
python -m expoflow missing <project>
```

## 输出

| 产物 | 位置 |
|---|---|
| 原始页面文本 | `01-原始数据/<source_id>.txt` |
| 采集日志 | `01-原始数据/collect_log.json` |
| 缺失清单 | `01-原始数据/missing.json` |
| 数据台账 | `sources.json` |
| 交叉验证报告 | `02-市场调研/cross_validate.json` |

每条数据必含 13 个字段：`data_id / metric / value / unit / region / period /
source_name / source_url / publish_date / collected_at / caliber / category / verify_status`

## 验收标准

1. 每条数据都有真实 http(s) 原始链接，可点击访问
2. 单位与口径明确；口径缺失的数据标记出来
3. 缺失指标在 `missing.json` 中逐条列出，`value` 为 `null`，**不是 0**
4. 数据分类取自固定枚举：官方统计 / 企业公开披露 / 第三方研究 / 用户提供 / 模型预测 / 未验证信息
5. 过期数据按 freshness 规则标记 `stale`，不得当当前数据用
6. 采集失败必须记录具体原因（HTTP 状态、超时、后端不可用）

## 禁止事项

- 编造数值或按"常识"补全
- 把 A 城市数据用于 B 城市
- 把模型预测写入官方统计分类
- 无来源链接的数据入库
- 对冲突值擅自取平均

## 指标抽取口径参考

| 指标 | 常见表述 | 注意 |
|---|---|---|
| 地区生产总值 | "实现地区生产总值 X 亿元" | 注意"万亿元"需换算 |
| 常住人口 | "年末常住人口 X 万人" | 区别于户籍人口 |
| 居民收入 | "居民人均可支配收入 X 元" | 全体/城镇/农村口径不同 |
| 社零 | "社会消费品零售总额 X 亿元" | 是否含批发需看口径 |
| 游客 | "接待游客 X 万人次" | 国内/入境口径 |

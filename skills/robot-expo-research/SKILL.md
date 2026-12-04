---
name: robot-expo-research
description: 机器人展会与竞品调研 Skill。用于调研国内机器人展会、商场机器人活动、互动体验形式、机器人表演、科普研学、同类项目定价、传播效果、消费者评价与成功/失败案例。当用户要"看同行怎么做""找同类案例""查竞品定价""做竞品分析"时使用。无真实证据时必须保持 pending_evidence，不得生成虚构案例。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: competitor_analysis
  hard_restriction: 不得生成虚构案例
---

# ExpoFlow · 机器人展会与竞品调研

## 何时用

- 需要同类项目对照定价
- 需要验证互动形式是否可行
- 需要成功/失败案例支撑策划判断
- 需要传播效果参考

## 最重要的一条限制

**不得生成虚构案例。**

竞品分析最容易出的问题是"看起来很专业但全是编的"。
系统默认把 `competitor_analysis` 保持在 `pending_evidence`，
只有真实采集到证据才填。

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 项目 ID | 是 | 结果写入 03-竞品分析 |
| 调研范围 | 否 | 城市/区域/时间窗 |
| 已知案例 URL | 否 | 用户提供的具体链接 |

## 调研维度

| 维度 | 采集方式 |
|---|---|
| 展会名称 / 主办方 / 时间地点 | 官网、新闻稿 |
| 展期天数 | 官网公告 |
| 票价 | 票务平台公开页 |
| 参展商数量 | 官方通稿 |
| 观众规模 | 官方通稿或媒体报道（注意口径） |
| 机器人互动形式 | 现场图文/视频、报道描述 |
| 传播效果 | 可核查指标：话题阅读、媒体篇数、平台互动量 |
| 消费者评价 | 点评/社交平台公开评论摘录 |
| 结果判定 | 有明确后续信息的才算，否则标"结果未知" |

## 执行规范

### 1. 按真实 URL 采集

```bash
python -m expoflow collect <project> --url "<展会官网>"
python -m expoflow collect <project> --url "<新闻报道>"
```

### 2. 结构化写入

采集后人工（或 Agent 阅读原文后）整理成 `03-竞品分析/competitors.json` 的 `entries`：

```json
{
  "name": "展会名称",
  "city": "举办城市",
  "date": "2025-08",
  "organizer": "主办方",
  "days": 3,
  "ticket": "60-120元",
  "exhibitors": 120,
  "visitors": "8万人次",
  "visitor_caliber": "主办方公布，含重复入场",
  "interactions": ["人形机器人表演", "编程体验", "机器狗互动"],
  "reach_metrics": {"weibo_topic": "1.2亿阅读", "news_count": 35},
  "reviews_summary": "排队时间长；低龄儿童体验不足",
  "outcome": "success",
  "outcome_evidence": "次年续办并扩馆",
  "sources": ["https://..."],
  "category": "user_provided"
}
```

### 3. 查状态

```bash
python -m expoflow stage competitor_analysis <project>
```

`entries` 为空时输出 `status: pending_evidence`。这是**正常状态**，不是失败。

## 输出

| 产物 | 位置 |
|---|---|
| 竞品条目 | `03-竞品分析/competitors.json` |
| 原始页面 | `01-原始数据/` |

## 验收标准

1. 每个案例至少 1 个可点击来源
2. 观众规模标注口径（是否含重复入场、是否含工作人员）
3. 结果判定（成功/失败）必须有证据；无证据写 `unknown`
4. 传播数据只写可核查指标，不写"反响热烈"这类无据描述
5. 定价信息标明票种与时间，不能只给区间而不说范围
6. `pending_evidence` 状态在质量审核时会被标注，不得伪装成已完成

## 与其他阶段的衔接

- 定价 → 供 `data-modeling` 校准票价假设
- 互动形式 → 供 `expo-planning` 判断可行性
- 失败原因 → 供 `expo-planning` 写风险预案
- 传播指标 → 供 `expo-planning` 写传播建议

**注意**：竞品定价是参考，不是可以直接照搬的定价依据。
本城市消费水平与商场定位不同，定价需重新测算。

## 常见错误

| 错误 | 后果 |
|---|---|
| 凭印象写案例 | 策划建立在虚假前提上 |
| 把媒体报道的"预计观众"当实际观众 | 高估市场 |
| 只找成功案例 | 风险预案缺失 |
| 传播数据写形容词不写数字 | 无法核查 |

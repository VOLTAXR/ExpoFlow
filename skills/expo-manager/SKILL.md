---
name: expo-manager
description: 展会策划项目的主控 Skill。用于新建项目、查看或推进 14 阶段工作流状态、断点续跑、单阶段重跑、人工确认闸门。当用户说"新建展会项目""推进项目""看进度""继续跑""重跑某阶段""项目卡住了"时使用。不负责具体调研、测算或报告生成，那些由其它 Skill 承担。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: init, prerequisites, human_confirm, archive
---

# ExpoFlow · 项目管理

## 何时用

- 新建展会项目
- 查看项目当前阶段与阻塞原因
- 中断后继续跑
- 单独重跑某个阶段
- 通过或驳回人工确认闸门

## 前置

工作区根目录自动探测；也可显式指定：

```bash
export EXPOFLOW_HOME=/path/to/AI-Expo
```

确认核心可用：

```bash
python -m expoflow doctor
```

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 城市 | 是 | 如 苏州 |
| 商场 | 是 | 如 龙湖星湖天街 |
| 项目编号 | 否 | 缺省自动递增，如 T01 |
| 是否真实项目 | 否 | 默认模拟项目，必须显式 `--real` 才是真实项目 |

## 执行规范

### 1. 新建项目

```bash
python -m expoflow new 苏州 龙湖星湖天街 --seq T01
```

生成 `projects/苏州-龙湖星湖天街-T01/`，含 10 个标准子目录、
`project.json`、`status.json`、`sources.json`。

**禁止**：把模拟项目标成真实项目；在未确认城市数据源前直接采集。

### 2. 查看状态

```bash
python -m expoflow status <project>
```

输出 14 阶段状态。关注：

- `summary.next` —— 下一个待执行阶段
- `stages[].status` —— pending / running / done / failed / blocked
- `human_gate.approved` —— 人工闸门是否已开

### 3. 推进 / 续跑

```bash
python -m expoflow auto <project>            # 从头跑（已完成阶段自动跳过）
python -m expoflow resume <project>          # 只跑未完成阶段
python -m expoflow stage clean <project>     # 单阶段
python -m expoflow stage clean <project> --force   # 强制重跑
```

### 4. 人工闸门

`deliver` / `quality_audit` / `archive` 之前必须通过闸门：

```bash
python -m expoflow approve <project> --note "确认策划方向、预算与设备清单"
python -m expoflow reject  <project> --note "票价偏高，需重做测算"
```

驳回后应回到对应阶段重跑，而不是跳过。

## 输出

| 文件 | 位置 | 说明 |
|---|---|---|
| project.json | 项目根 | 项目元信息 |
| status.json | 项目根 | 阶段状态与闸门 |
| sources.json | 项目根 | 数据台账 |
| execution.log.jsonl | 项目根 | 项目级执行日志 |

## 验收标准

1. `status` 能正确反映 14 个阶段，且 `next` 指向真实待办阶段
2. 已 `done` 的阶段在 `resume` 时不被重跑
3. 未满足依赖时执行下游阶段，返回 `blocked` 且给出缺失依赖
4. 闸门未开时 `deliver` 被拒绝，错误信息指明如何开闸
5. 重试次数耗尽后再执行同一阶段仍能成功（不因累计次数锁死）
6. 单项目数据不外溢到其它项目

## 常见故障

| 现象 | 原因 | 处理 |
|---|---|---|
| `项目不存在` | 目录名与 project.json 不匹配 | `python -m expoflow list` 查真实 ID |
| `blocked: 依赖未完成` | 上游阶段未 done | 先跑上游，或 `--force` 明确越级 |
| `人工闸门阻塞` | 未 approve | 走 approve，不要绕过 |
| `城市 X 未登记数据源` | sources.py 无该城市 | 登记官方入口后再采集，禁止跨城混用 |

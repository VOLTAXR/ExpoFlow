---
description: 执行市场分析、竞品分析与用户分析
argument-hint: "<项目ID>"
---
执行 ExpoFlow 分析阶段。

项目：`$ARGUMENTS`

前置：采集与清洗已完成。

步骤：

1. 确认前置阶段状态：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow status <项目ID>
   ```

2. 市场分析：
   ```bash
   python -m expoflow stage market_analysis <项目ID> --force
   ```
   产出去向：`02-市场调研/market_analysis.json`

3. 竞品分析：
   ```bash
   python -m expoflow stage competitor_analysis <项目ID> --force
   ```
   产出去向：`03-竞品分析/competitors.json`

   注意：无真实证据时该阶段保持 `pending_evidence`，这是正常状态。
   若用户提供了真实案例 URL，先采集：
   ```bash
   python -m expoflow collect <项目ID> --url "<案例链接>"
   ```

4. 用户分析：
   ```bash
   python -m expoflow stage audience_analysis <项目ID> --force
   ```
   产出去向：`04-用户分析/audience.json`

5. 汇报要点：
   - 市场结论（基于真实数据的几条）
   - 缺失指标对结论的影响
   - 竞品证据状态（有/无）
   - 人群证据构成（surveyed 几个 / inferred 几个）

关键规则：
- 结论只能来自已登记数据，不得凭"常识"补充
- 缺失指标不得推断
- 竞品不得虚构案例
- inferred（推理）不得表述为调查结论

如实报告哪些是数据支撑、哪些是推理。

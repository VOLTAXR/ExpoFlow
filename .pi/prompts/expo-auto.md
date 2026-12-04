---
description: 跑完整展会策划工作流（init 到 archive 全 14 阶段）
argument-hint: "<项目ID>"
---
执行 ExpoFlow 完整工作流。

项目：`$ARGUMENTS`

步骤：

1. 确认项目存在：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow status <项目ID>
   ```
   项目不存在则提示用户先用 `/expo-new` 创建。

2. 查看当前进度，确认从哪个阶段开始。已完成阶段会自动跳过。

3. 执行全流程：
   ```bash
   python -m expoflow auto <项目ID>
   ```

4. 工作流会在 `human_confirm` 阶段停下，因为对外交付需要人工确认。
   这是设计行为，不是失败。

5. 到达人工闸门时，向用户汇报：
   - 已完成阶段的摘要（数据条数、测算结论）
   - 需要确认的四件事：最终策划方向、实际预算、设备清单、商业模式
   - 等待用户明确答复后再执行：
     ```bash
     python -m expoflow approve <项目ID> --note "<用户确认内容>"
     python -m expoflow auto <项目ID> --stages human_confirm,deliver,quality_audit,archive
     ```

6. 任何阶段失败，读日志定位，不要跳过：
   ```bash
   python -m expoflow log <项目ID> -n 50
   ```

关键规则：
- 不得跳过 human_confirm 直接生成对外文件
- 不得为了让流程通过而修改审核阈值
- 采集失败要如实报告失败原因，不能说"已完成调研"
- 测算结果必须来自 Python 计算，不得自行估算

结束时报告：最终阶段状态、交付文件路径、未解决的问题。

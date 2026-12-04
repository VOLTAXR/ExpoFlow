---
description: 断点续跑（从中断处继续）
argument-hint: "<项目ID>"
---
执行 ExpoFlow 断点续跑。

项目：`$ARGUMENTS`

步骤：

1. 先看当前状态，确认从哪里断的：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow status <项目ID>
   ```

2. 查看中断原因（若有失败阶段）：
   ```bash
   python -m expoflow log <项目ID> -n 40
   ```

3. 判断是否可以续跑：

   | 情况 | 处理 |
   |---|---|
   | 阶段 failed，原因已修复 | 直接 resume |
   | 阶段 blocked，依赖未完成 | 先补上游 |
   | 人工闸门未开 | 走 approve 再续 |
   | 数据源不可用 | 修复检索后端或改离线模式 |

4. 续跑：
   ```bash
   python -m expoflow resume <项目ID>
   ```

   `resume` 只跑未完成阶段，已 `done` 的不会重跑。

5. 若只想重跑某一个阶段（不改动下游）：
   ```bash
   python -m expoflow stage <阶段名> <项目ID> --force
   ```

6. 若某阶段结果不可用，需要连同下游一起重做：
   ```bash
   python -m expoflow reset <阶段名> <项目ID>
   python -m expoflow resume <项目ID>
   ```

7. 汇报：从哪个阶段继续、跑完哪些、还剩哪些、有无新失败。

关键规则：
- 不得跳过失败阶段直接跑下游
- 不得为了"跳过卡点"而强行把所有阶段标成 done
- 人工闸门必须真实通过，不能绕过
- 修复根因再续跑，不要反复重试同一个必然失败的操作

若反复失败，明确告诉用户阻塞点与需要什么条件才能继续。

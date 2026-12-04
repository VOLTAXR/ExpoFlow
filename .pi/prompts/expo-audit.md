---
description: 质量审核（九项标准）
argument-hint: "<项目ID>"
---
执行 ExpoFlow 质量审核。

项目：`$ARGUMENTS`

步骤：

1. 运行审核：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow stage quality_audit <项目ID> --force
   ```

2. 读取报告：
   ```bash
   cat projects/<项目ID>/08-质量审核/audit_report.md
   ```

3. 解读结果：
   - `result: pass` → 可归档
   - `result: fail` → 看 `blocking` 与 `fix_targets`

4. 汇报九项明细：

   | 审核项 | 结果 | 说明 |
   |---|---|---|
   | 数据真实性 | | |
   | 来源可追溯性 | | |
   | 数据时效性 | | |
   | 统计口径一致性 | | |
   | 计算准确性 | | |
   | 逻辑完整性 | | |
   | 策划可行性 | | |
   | 文件完整性 | | |
   | 文档排版质量 | | |

5. 若不通过，按 `fix_targets` 返修：
   ```bash
   python -m expoflow reset <失败阶段> <项目ID>
   python -m expoflow stage <失败阶段> <项目ID> --force
   python -m expoflow stage quality_audit <项目ID> --force
   ```

6. 全部通过后执行归档：
   ```bash
   python -m expoflow stage archive <项目ID>
   ```

关键规则：
- 九项必须全覆盖，不能只查几项
- 计算准确性是独立复算，不读已有结果
- 不得调松阈值让检查通过
- 审核不通过不得归档，这是硬约束
- minor 项不阻断，但要如实列出

若用户质疑审核结果，说明具体是哪一项、检查逻辑是什么，
不要为了让用户满意而改结论。

---
description: 生成 Word / Excel / PPT 交付文件
argument-hint: "<项目ID>"
---
执行 ExpoFlow 交付物生成。

项目：`$ARGUMENTS`

**前置硬性条件：必须已通过人工确认闸门。**

步骤：

1. 检查闸门状态：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow status <项目ID>
   ```

   看 `human_gate.approved`。若为 false，**停下来问用户**：
   - 最终策划方向是否确认
   - 实际预算是否确认
   - 设备清单是否提供
   - 商业模式是否确定

   用户确认后再执行：
   ```bash
   python -m expoflow approve <项目ID> --note "<用户确认的具体内容>"
   ```

2. 生成文件：
   ```bash
   python -m expoflow stage deliver <项目ID>
   ```

3. 检查依赖是否齐全（缺哪个就装哪个，不必全装）：
   ```bash
   python -c "
   from expoflow import render
   print('可用:', render.available())
   print('缺失:', render.missing_packages())
   "
   ```

4. 汇报产出：
   ```bash
   ls -la projects/<项目ID>/07-交付文件/
   ```

5. 逐个说明文件用途：
   - `.docx` 市场调研与分析报告 —— 给客户/管理层的完整报告
   - `.xlsx` 商业测算模型 —— 可改参数自动重算
   - `.pptx` 策划方案 —— 汇报用

关键规则：
- 未过闸门不得生成对外文件，这是硬约束
- 模拟项目生成的文件必须带 `【模拟测试数据｜非真实项目】`
- 不得手工改文档里的数字而不改模型
- 生成后提示用户用 Word 打开 docx 按 F9 更新目录

若生成失败，读错误定位：
- `#NAME?` → 公式有误
- 字体错乱 → 平台缺中文字体
- 图表空白 → series 数据为空

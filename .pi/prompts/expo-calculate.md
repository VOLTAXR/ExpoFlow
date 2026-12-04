---
description: 执行商业测算（三情景 + 敏感性分析）
argument-hint: "<项目ID>"
---
执行 ExpoFlow 商业测算。

项目：`$ARGUMENTS`

步骤：

1. 确认市场分析已完成：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow status <项目ID>
   ```

2. 检查关键输入是否齐全。**商场日均客流是最关键的未知项**：
   ```bash
   python -m expoflow missing <项目ID> --metrics "商场日均客流,年末常住人口,地区生产总值"
   ```

3. 若商场客流缺失，模型会用假设值并在 `input_assumptions` 标注。
   这是允许的，但**必须在汇报中明说"客流为假设值，未经实测"**。

4. 如需覆盖参数，先改 `projects/<项目ID>/project.json` 的 `model_overrides`，
   或直接跑默认：
   ```bash
   python -m expoflow stage financial_model <项目ID> --force
   ```

5. 读取结果：
   ```bash
   python -c "
   import json
   d = json.load(open('projects/<项目ID>/05-数据测算/model.json', encoding='utf-8'))
   print('基准利润:', d['base_summary']['profit'])
   print('ROI:', d['base_summary']['roi'])
   print('盈亏平衡付费人次:', d['base_summary']['breakeven_paid_visitors'])
   print('容量利用率:', d['base_summary']['capacity_utilization'])
   for s in d['scenarios']:
       print(s['label'], s['profit'], s['roi'])
   "
   ```

6. 检查容量约束：
   - 容量利用率 > 100% → 需扩容或限流
   - 机器人接待负荷 > 100% → 需加台或延长开放

7. 汇报：三情景利润与 ROI、盈亏平衡点、最敏感的驱动因子前 3 名、所有假设。

关键规则：
- 数值必须由 Python 算出，不得心算或估算
- 三情景都要报，不能只报基准
- 容量超载不得通过调低参与率掩盖
- 模型预测不得表述为已发生事实
- 商业模式未明确时（自营/联营/分成），先问用户再出结论

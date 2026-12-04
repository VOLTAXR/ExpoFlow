---
description: 生成展会策划方案
argument-hint: "<项目ID>"
---
执行 ExpoFlow 展会策划阶段。

项目：`$ARGUMENTS`

前置：测算已完成。

步骤：

1. 确认设备清单状态：
   ```bash
   cd /mnt/d/AI-Expo
   python -c "
   import json
   p = json.load(open('projects/<项目ID>/project.json', encoding='utf-8'))
   print('机器人清单:', p.get('robot_list') or '未提供')
   "
   ```

2. 执行策划：
   ```bash
   python -m expoflow stage planning <项目ID> --force
   ```

3. 读取并展示要点：
   ```bash
   python -c "
   import json
   d = json.load(open('projects/<项目ID>/06-展会策划/plan.json', encoding='utf-8'))
   print('定位:', d['positioning']['one_line'])
   print('主题:', d['theme']['name'])
   print('展区数:', len(d['zones']))
   print('设备前提:', d['robot_requirements']['note'])
   "
   ```

4. 汇报结构：定位、主题、亮点、展区规划、动线、亲子活动、科普内容、传播建议、风险预案。

关键规则（必须遵守）：
- **设备清单为空时，绝不写具体机器人型号**
  只描述能力需求：角色、需要的能力、数量、安全要求
- 展区承载量必须与测算模型的容量假设一致
- 亮点要可执行，不能是"科技感十足"这类形容词
- 风险预案至少覆盖设备故障、客流不足、排队投诉、儿童安全四类
- 明确列出需人工确认的事项

5. 输出后提示用户：
   策划方向、预算、设备清单、商业模式需人工确认，
   确认后走 `/expo-report` 生成交付文件。

若用户对策划提出修改（如调整展区、换主题），
修改 `06-展会策划/plan.json` 或通过 `model_overrides` 调整后重跑对应阶段。

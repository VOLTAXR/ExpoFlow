---
description: 采集城市与商场公开数据并登记台账
argument-hint: "<项目ID> [城市]"
---
执行 ExpoFlow 数据采集阶段。

项目：`$ARGUMENTS`

步骤：

1. 检查当前可用的检索后端：
   ```bash
   cd /mnt/d/AI-Expo
   python -m expoflow research probe
   ```

2. 执行采集：
   ```bash
   python -m expoflow collect <项目ID>
   ```

3. 抽取入库与去重：
   ```bash
   python -m expoflow stage clean <项目ID> --force
   ```

4. 交叉验证：
   ```bash
   python -m expoflow stage cross_validate <项目ID> --force
   ```

5. 检查缺失：
   ```bash
   python -m expoflow missing <项目ID>
   ```

6. 向用户汇报：
   - 成功采集的数据源数量与名称
   - 提取到的指标清单（指标名、数值、单位、来源）
   - 缺失指标清单
   - 冲突指标清单（需人工判定）

关键规则：
- 每条数据必须有可点击原始链接
- 缺失指标留空，不得填 0 或用"经验值"补
- 冲突值不取平均，标记 conflicted 交人工
- 采集失败如实报告，不得声称完成
- 若城市未登记数据源，明确告知，不要跨城混用

遇到全部后端不可用时，提示用户三种选择：
安装 Ego Lite、配置 Search MCP、或把资料放入 `knowledge/inbox/` 走离线模式。

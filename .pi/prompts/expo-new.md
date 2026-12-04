---
description: 新建展会策划项目（城市 + 商场）
argument-hint: "<城市> <商场> [项目编号]"
---
执行 ExpoFlow 项目初始化。

步骤：

1. 从参数解析城市、商场、可选项目编号：`$ARGUMENTS`
2. 运行环境自检，确认核心可用：
   ```bash
   python -m expoflow doctor
   ```
3. 若当前工作目录不是 ExpoFlow 根目录，先进入：
   ```bash
   cd /mnt/d/AI-Expo    # WSL 下；Windows 下为 D:\AI-Expo
   ```
4. 创建项目：
   ```bash
   python -m expoflow new <城市> <商场> [--seq <编号>]
   ```
5. 读取并展示生成的项目结构，确认 10 个子目录、project.json、status.json、sources.json 都已创建。
6. 提示用户下一步：运行 `/expo-research` 采集数据，或 `/expo-auto` 跑完整流程。

注意：
- 未加 `--real` 时项目为模拟项目，报告中会带模拟标记
- 不得跳过 doctor 检查
- 若城市没有登记数据源，明确告知用户需要先登记，不要用其它城市数据顶替

完成后用一句话报告项目 ID 与路径。

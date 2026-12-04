## 改动说明

<!-- 一句话说清这个 PR 做了什么 -->

## 关联 Issue

Closes #

## 改动类型

- [ ] 新功能
- [ ] 修复
- [ ] 文档
- [ ] 重构（无行为变化）
- [ ] 测试
- [ ] 其它

## 影响范围

- [ ] 核心引擎
- [ ] Skills
- [ ] Agent 适配
- [ ] 检索后端
- [ ] 报告生成
- [ ] 测试
- [ ] 文档

## 测试结果

**必须贴真实输出，不接受"已测试通过"这类描述。**

```bash
python tests/test_core_engine.py
```

```
粘贴输出
```

```bash
python tests/test_research_routing.py
```

```
粘贴输出
```

```bash
python tests/validate_skills.py
python tests/validate_schemas.py
python tests/test_formula.py
```

```
粘贴输出
```

## 数据可信度影响

<!--
如果改动了数据校验、缺失值处理、时效判定、分类枚举，
说明为什么改动后数据仍然可信。
没有影响就写"无"。
-->

## 兼容性

- [ ] 不破坏现有项目数据格式
- [ ] 不引入必需的新依赖
- [ ] 核心包仍未依赖任何 Agent
- [ ] 跨平台（Windows / macOS / Linux）可运行

## 检查清单

- [ ] 已阅读 CONTRIBUTING.md
- [ ] 测试真实运行过，输出贴在上面
- [ ] 未提交真实项目数据或凭据
- [ ] 新增可选依赖已登记到 `runtime.py`
- [ ] 新增 Skill 已通过 `validate_skills.py`
- [ ] 未放宽数据校验（若放宽已在上方说明理由）

## 截图 / 附加信息

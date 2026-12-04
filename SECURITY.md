# 安全策略

## 报告漏洞

**不要**在公开 Issue 中提交安全问题。

请通过以下方式私下报告：

- GitHub Security Advisory：https://github.com/VOLTAXR/ExpoFlow/security/advisories/new（推荐）
- 或开 Issue 并标注 `security`（不要在 Issue 里贴敏感细节）

请包含：

- 影响范围与复现步骤
- 是否需要特殊配置才能触发
- 你认为是哪个组件的问题
- 可选：修复建议

我们会在 7 天内确认收到，30 天内给出处理计划。

## 支持版本

| 版本 | 支持 |
|---|---|
| 1.x | 是 |
| < 1.0 | 否 |

## 本项目的安全边界

### 设计上避免的风险

| 风险 | 措施 |
|---|---|
| 凭据泄露 | `.gitignore` 排除 `.env`、`*.pem`、`*.key`、`credentials/`；`.env.example` 不含真实密钥 |
| 真实项目数据外泄 | `projects/`、`knowledge/*.json`、`logs/` 默认不进仓库 |
| 越界写入 | `paths.assert_in_workspace` 限制写入工作区内 |
| 静默安装 | 不自动安装浏览器、不自动调用付费 API |
| 绕过访问控制 | 采集遵守站点访问控制，不做验证码绕过 |
| 个人敏感信息 | 不采集无关个人数据 |

### 明确的非目标

ExpoFlow **不是**：

- 沙箱。核心与 Agent 运行在同一用户权限下
- 认证系统。它不管理你的账号密码
- 数据加密工具。台账以明文 JSON 存储
- 网络隔离器。检索后端会访问外部网络

### 你必须自己负责的

1. **凭据保管** — 放在 `.env`，不要写进代码或提交
2. **项目数据隔离** — 真实项目数据不要放进公开仓库
3. **采集合规** — 遵守目标站点的 robots.txt 与使用条款
4. **对外交付审核** — 生成的文件交付前自行审核
5. **Agent 权限** — 你给 Agent 的权限就是它能用的权限

## 数据分类与敏感度

| 分类 | 敏感度 | 可否公开 |
|---|---|---|
| 官方统计数据 | 低 | 可，注明来源 |
| 企业公开披露 | 中 | 可，注明来源 |
| 第三方研究报告 | 中 | 注意其授权条款 |
| 用户提供 | **高** | 需授权 |
| 商场内部经营数据 | **高** | 需商场书面同意 |
| 模型预测 | 低 | 可，须标明是预测 |

**商场内部经营数据（销售额、租金、租户结构）属商业机密。**
未获书面同意不得写入任何对外文件，也不得提交到公开仓库。

## 仓库卫生

发布前执行：

```bash
# 1. 敏感信息扫描
gitleaks detect --source . --verbose

# 2. 确认被忽略的文件确实没被跟踪
git ls-files | grep -E '\.(env|pem|key)$' && echo "发现问题" || echo "干净"
git ls-files | grep -E '^projects/' && echo "发现问题" || echo "干净"

# 3. 检查历史提交（首次公开前必做）
gitleaks detect --source . --log-opts="--all" --verbose

# 4. 确认没有真实项目数据
ls projects/ 2>/dev/null | grep -v README || echo "无真实项目"
```

## 依赖安全

- 核心零第三方依赖（仅标准库；PyYAML 可选）
- 可选依赖见 `docs/third-party.md`
- 不引入未审查的远程脚本执行
- `playwright` / `crawl4ai` / `firecrawl` 均为可选，需用户显式安装

## 已知限制

1. `WebFetchBackend` 使用标准库 urllib，不做内容安全过滤；抓取的页面内容视为不可信输入
2. `SearchMcpBackend` 会把 query 传给用户配置的外部命令，该命令的行为由用户负责
3. `LocalFilesBackend` 读取 `knowledge/inbox/` 下所有文本文件，不做内容审查
4. 台账为明文存储，不含加密

这些是有意为之的取舍，不是漏洞。若你认为某处越过了合理边界，请报告。

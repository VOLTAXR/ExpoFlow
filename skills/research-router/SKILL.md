---
name: research-router
description: 统一数据检索路由 Skill。用于在多种检索后端之间自动选择与降级：Agent 原生联网搜索、Ego Lite 浏览器、Search MCP、Playwright、公开网页抓取、本地资料。当用户问"用什么工具查""检索失败怎么办""能不能不用 Ego Lite""离线怎么跑"时使用。Ego Lite 为可选增强，不是必需依赖。
license: MIT
metadata:
  expoflow_version: "1.0.0"
  stage_owner: collect
  hard_restriction: 不静默安装浏览器，不静默调用付费服务
---

# ExpoFlow · 检索路由

## 何时用

- 不清楚当前环境能用什么检索方式
- 检索失败需要排查
- 想改用/不用某个后端
- 需要离线运行

## 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| 目标 URL 或本地文件 | 是 | 检索对象 |
| 后端偏好 | 否 | `--backend` 指定，缺省按优先级 |
| 模式 | 否 | `offline` / `basic` / `enhanced` |
| 超时与重试 | 否 | 默认 45s / 2 次 |

## 输出

统一结构，所有后端返回同一个 `FetchResult`：

| 字段 | 说明 |
|---|---|
| `ok` | 是否成功 |
| `backend` | 实际使用的后端 |
| `url` / `final_url` | 原始与最终链接 |
| `title` / `text` | 标题与正文纯文本 |
| `links` / `tables` | 结构化抽取（可选） |
| `elapsed_ms` | 耗时 |
| `error` | 失败原因（含尝试链） |
| `attempts` | 每次尝试的后端与结果 |

## 执行规范

### 1. 先探测能力

```bash
python -m expoflow research probe
```

### 2. 按需抓取

```bash
python -m expoflow research fetch <url> [--backend X] [--mode Y]
```

### 3. 批量采集走项目管线

```bash
python -m expoflow collect <project> [--mode offline|basic|enhanced]
```

### 4. 失败时读 attempts 定位

`attempts` 数组记录了每个后端的每次尝试，据此判断是网络、渲染还是配置问题。

## 三种运行模式

| 模式 | 条件 | 能力 |
|---|---|---|
| `offline` | 仅本地资料可用 | 读 knowledge/inbox 里的文件，做分析测算出报告 |
| `basic` | 有任意在线后端（不含 Ego） | 标准网页抓取 + Agent 原生搜索 |
| `enhanced` | Ego Lite 可用 | 浏览器渲染、JS 页面、登录态页面 |

模式自动判定，不需要手工设置。

## 默认优先级

```
用户明确指定的工具
    ↓
Agent 原生联网搜索
    ↓
Ego Lite（已装且可用）
    ↓
已配置的 Search MCP
    ↓
公开网页抓取
    ↓
本地资料
```

失败自动降级到下一个，每次尝试都记录原因。

## 检查当前能力

```bash
python -m expoflow research probe
```

输出每个后端的真实可用状态与理由，例如：

```
ego_lite     available=True   ego-browser 0.6.4.28
web_fetch    available=True   标准库 urllib 可用（不支持 JS 渲染）
playwright   available=False  未安装 playwright（可选）
search_mcp   available=False  未启用（在 config 中配置后启用）
local_files  available=True   knowledge/inbox 可用
```

**这是真实探测结果，不是能力清单。** `available=False` 就是当前用不了。

## 指定后端

```bash
# 只用 Ego Lite
python -m expoflow research fetch https://example.com --backend ego_lite

# 只用本地资料
python -m expoflow research fetch mydata.pdf --backend local_files

# 强制离线
python -m expoflow research fetch anything --mode offline
```

批量采集时通过 `--mode` 控制整体行为：

```bash
python -m expoflow collect <project> --mode offline
```

## 配置 Search MCP

在 `config/expoflow.yaml`：

```yaml
research:
  search_mcp:
    enabled: true
    command: ["npx", "-y", "@your/search-mcp"]
    tool: "search"
    timeout_seconds: 60
    env:
      YOUR_API_KEY: "${YOUR_API_KEY}"
```

不配也能用，只是该后端显示不可用。

## 配置 Playwright

```bash
pip install expoflow[browser]
```

默认 `channel: chrome` 复用本机已装浏览器，不再下载 Chromium。
若想用自带 Chromium：`python -m playwright install chromium`（可选，不自动执行）。

## 离线模式

### 放置资料

```bash
cp 你的资料.pdf knowledge/inbox/
```

支持：PDF / Word / Excel / PPT / CSV / TXT / Markdown / JSON

图片需 OCR，默认不启用（会明确报错而不是静默跳过）。

### 查看可读性

```bash
python -m expoflow research offline
```

输出每个文件是否可读、缺哪个依赖。

### 导入结构化数据

```bash
python -m expoflow ingest <project> --file my_data.json
```

离线数据的分类固定为 `user_provided`，验证状态 `unverified`。

## 重要限制

**离线模式不得伪造实时调研结果。**

- 不能因为"我知道苏州 GDP 大概多少"就填进去
- 所有数值必须来自 inbox 里的文件或用户显式提供
- 缺失就是缺失，写入 `missing.json`

## 故障排查

| 现象 | 检查 | 处理 |
|---|---|---|
| 全部后端失败 | `research probe` | 看哪个 available=True |
| Ego 显示不可用但已安装 | `ego-browser --version` 能否执行 | 检查 PATH 或候选路径 |
| web_fetch 报 SSL 错误 | 目标站点证书/代理 | 改用 ego_lite 或 playwright |
| 抓到的页面是空的 | 页面需要 JS 渲染 | 用 ego_lite 或 playwright |
| 本地 PDF 读不了 | 缺 pypdf/PyMuPDF | `pip install pypdf` |
| 图片资料读不了 | 需 OCR | 提供文本版，或自建 OCR 流程 |

## 验收标准

1. `research probe` 的输出与实际调用结果一致（不能显示可用却调不通）
2. 任一后端失败能降级到下一个并记录原因
3. 全部失败时给出明确错误，不是静默返回空
4. 无 Ego Lite 环境下 `basic` 模式可用
5. 无网络环境下 `offline` 模式可用
6. 不自动安装任何浏览器，不自动调用付费 API

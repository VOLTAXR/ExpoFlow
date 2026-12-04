# Ego Lite 接入说明

Ego Lite 在 ExpoFlow 中是**可选增强**，不是必需依赖。

## 为什么是可选

Ego Lite 解决的是两个问题：

1. **JS 渲染** —— 目标页面内容由 JavaScript 动态生成，标准 HTTP 抓取只能拿到空壳
2. **登录态** —— 需要用户已登录的会话才能访问的页面

这两个问题不是所有数据采集都需要。政府统计网站、企业官网、新闻页面多数是静态或服务端渲染的，内置的 `web_fetch` 后端就能取到。

所以：**没有 Ego Lite，ExpoFlow 运行在 `basic` 模式；有它，升级为 `enhanced` 模式。**

## 检测方式

```bash
python -m expoflow research probe
```

输出中找 `ego_lite` 一行：

```
ego_lite     available=True   ego-browser 0.6.4.28
```

或：

```
ego_lite     available=False  未安装 Ego Lite（可选）。安装后自动启用；当前可改用 Agent 原生搜索或本地资料。
```

**这是真实探测，不是能力清单。** `available=False` 就是当前用不了。

## 探测逻辑

适配器按以下顺序查找 `ego-browser`：

1. `PATH` 上的 `ego-browser`
2. `~/.local/share/ego/active_version_dir/ego-browser`
3. `~/.local/share/ego/active_version_dir/ego-browser.exe`（Windows）
4. `/Applications/ego lite.app/Contents/MacOS/ego-browser`（macOS）
5. `/usr/local/bin/ego-browser`（Linux）
6. `C:\Users\<user>\.local\share\ego\active_version_dir\ego-browser.exe`

找不到 → `available=False`，**不抛异常，不影响其它后端**。

找到后执行 `ego-browser --version` 确认可执行，失败同样标记不可用。

## 调用方式（实测）

Ego Lite 的官方接口是 `ego-browser` CLI，通过 `nodejs` 子命令执行 Node ESM 脚本：

```bash
ego-browser nodejs -e "await import('file:///path/to/runner.mjs')"
```

脚本内可用 API（来自 `ego-browser skill` v2.2.1 文档）：

| API | 说明 |
|---|---|
| `taskSpace(name)` | 创建或复用任务空间 |
| `task.page("p1")` | 取页面句柄 |
| `page.goto(url, {timeout})` | 导航 |
| `page.evaluate(fn)` | 在页面内执行 JS 并返回结果 |
| `page.title()` / `page.url()` | 取标题与地址 |
| `task.finish({ keep: [] })` | 结束会话，释放页面 |

### 两个实测踩到的坑

**坑一：`ego-browser nodejs` 不转发额外 argv。**

```bash
# 这样传参无效，脚本里 process.argv 只有 ego.exe
ego-browser nodejs -e "await import('...')" /path/to/task.json
```

`process.argv` 实际只有 `["C:\\Program Files\\Citro Labs\\ego lite\\Application\\ego.exe"]`。

**解法**：把任务参数写进 `task.json`，与 runner 脚本放同一临时目录，脚本用
`new URL("./task.json", import.meta.url)` 自读。

**坑二：不继承调用方环境变量。**

`process.env` 看不到你在 shell 里 `export` 的变量。

**解法**：所有输入要么写进 `task.json`，要么硬编码在脚本里。

## 适配器实现

位置：`adapters/research/ego-lite/backend.py`

关键逻辑：

```python
# 1. 每次运行创建临时目录
tmpdir = Path(tempfile.mkdtemp(prefix="ego-", dir=str(P.ROOT / "logs")))

# 2. 复制 runner 与写 task.json 到同一目录
shutil.copyfile(RUNNER_SRC, tmpdir / "ego_runner.mjs")
(tmpdir / "task.json").write_text(json.dumps(job), encoding="utf-8")

# 3. 通过 import 触发执行
expr = f"await import('file:///{runner.as_posix().lstrip('/')}')"
subprocess.run([cli, "nodejs", "-e", expr], ...)

# 4. 从 stdout 解析标记块
#    脚本输出 <<<EGO_JSON>>> {...} <<<END_EGO_JSON>>>
```

用标记块而不是直接输出 JSON 的原因：ego-browser 自身会打印启动日志，
直接输出 JSON 无法区分哪些是结果。

## 输出编码

Windows 控制台默认 GBK，ego-browser 输出可能是 UTF-8 或 GBK。
适配器按 `utf-8 → gbk → cp936 → latin-1` 顺序尝试解码，避免中文标题乱码。

## 使用方式

### 自动（推荐）

路由会自动选择：

```bash
python -m expoflow collect <project>
```

### 强制使用

```bash
python -m expoflow research fetch <url> --backend ego_lite
```

### 强制不用

```bash
python -m expoflow collect <project> --mode basic    # 不升级到 enhanced
python -m expoflow research fetch <url> --backend web_fetch
```

## 配置

在 `config/expoflow.yaml`：

```yaml
research:
  priority:
    - ego_lite        # 放在 web_fetch 之前会优先尝试
    - web_fetch
    - local_files

  ego_lite:
    enabled: true
    # cli: /custom/path/to/ego-browser
```

## 并发与速率

Ego Lite 的 TaskSpace 有并发限制。当前实现：

- `collect` 串行执行，每个源之间间隔 `min_interval_ms`（默认 2500ms）
- 单次任务超时 `timeout_ms`（默认 45s）
- 每个后端最多重试 2 次

需要并行时，为每个任务创建独立 TaskSpace（`space` 参数不同），
但注意不要超过 Ego 自身的页面预算。

## 限制

| 限制 | 说明 |
|---|---|
| 不绕过验证码 | 明确不支持，会被站点拦截 |
| 不绕过访问控制 | 需要登录的站点只用已登录会话 |
| 不支持无头批量 | 每次调用启动独立进程 |
| 依赖 Ego 版本 | 接口可能随版本变化，适配器按 0.6.x 编写 |

## 不装 Ego Lite 时的替代方案

按优先级：

1. **Agent 原生搜索** —— 让 Agent 自己检索，结果按统一结构导入（见 `adapters/research/native-search/`）
2. **Search MCP** —— 配置你自己的搜索服务
3. **Playwright** —— `pip install playwright`，复用本机浏览器
4. **内置 web_fetch** —— 零依赖，静态页面够用
5. **本地资料** —— 把资料放进 `knowledge/inbox/`，完全离线

## 卸载

Ego Lite 由用户自行安装，ExpoFlow 不改动其任何文件。
停止使用只需：

```yaml
research:
  ego_lite:
    enabled: false
```

或从 `priority` 列表中移除 `ego_lite`。

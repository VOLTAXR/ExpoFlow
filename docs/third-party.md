# 第三方依赖清单

本项目 MIT 许可。下表列出所有第三方依赖及其许可证。

**核心零必需依赖**：`core/expoflow/` 只使用 Python 标准库。
`PyYAML` 为可选——不装时使用内置默认配置。

## 必需（无）

无。核心可仅用标准库运行。

## 可选 Python 依赖

| 包 | 版本 | 许可证 | 用途 | 不装的影响 |
|---|---|---|---|---|
| `PyYAML` | ≥6.0 | MIT | 读取 `config/expoflow.yaml` | 用内置默认配置 |
| `python-docx` | ≥1.1 | MIT | 生成 Word 报告 | `deliver` 跳过 Word |
| `openpyxl` | ≥3.1 | MIT | 生成 Excel 模型 | `deliver` 跳过 Excel |
| `python-pptx` | ≥0.6.23 | MIT | 生成 PPT | `deliver` 跳过 PPT |
| `pypdf` | ≥4.0 | BSD-3-Clause | 读 PDF 资料 | 离线模式读不了 PDF |
| `PyMuPDF` (`fitz`) | ≥1.24 | **AGPL-3.0** | 读 PDF（替代方案） | 见下方说明 |
| `XlsxWriter` | ≥3.2 | BSD-2-Clause | Excel 高级图表 | 不影响（openpyxl 已够） |
| `pandas` | ≥2.0 | BSD-3-Clause | 大表统计 | 标准库可替代 |
| `duckdb` | ≥1.0 | MIT | SQL 分析大文件 | 不影响 |
| `matplotlib` | ≥3.8 | PSF-based (BSD-compatible) | 图表图片 | 不影响 |
| `playwright` | ≥1.40 | Apache-2.0 | 浏览器渲染检索 | 该后端不可用 |

### 关于 PyMuPDF 的 AGPL

`PyMuPDF` 是 **AGPL-3.0**。它是**可选**依赖，且仅在 `pypdf` 不可用时作为 PDF 读取的备选。

**如果你在闭源商业产品中使用 ExpoFlow，请避免安装 PyMuPDF，改用 `pypdf`（BSD-3-Clause）。**
代码里已实现：优先 `pypdf`，仅在其 ImportError 时才尝试 `fitz`。

## 可选外部工具（非 Python 包）

| 工具 | 许可证 | 用途 | 说明 |
|---|---|---|---|
| Ego Lite | 专有（Citro Labs） | 浏览器渲染检索 | **不随本项目分发**，用户自行安装 |
| Crawl4AI | Apache-2.0 | JS 渲染抓取 | 可选，不自动安装 |
| Firecrawl | AGPL-3.0 / 商业托管 | 结构化抓取 | 可选，需 API Key，**不自动调用** |
| Gitleaks | MIT | 敏感信息扫描 | 仅 CI 与发布前使用 |

## 依赖引入原则

1. **核心不引入强依赖** —— 缺任何可选包都能跑完 14 阶段，只是对应功能降级
2. **缺失时降级不崩溃** —— 每个可选模块的 ImportError 都被捕获并转为"该后端不可用"
3. **不自动安装** —— 不自动下载浏览器、不自动调用付费服务
4. **许可证兼容** —— 新增依赖必须与 MIT 兼容；AGPL 依赖仅作可选且需在本文档标注

## 如何验证许可证合规

```bash
# 列出已安装包的许可证（需 pip-licenses）
pip install pip-licenses
pip-licenses --format=markdown --with-urls

# 或手动检查关键包
python -c "
import importlib.metadata as m
for p in ['python-docx','openpyxl','python-pptx','PyYAML','pypdf']:
    try:
        md = m.metadata(p)
        print(f\"{p}: {md.get('License') or md.get('License-Expression') or 'see METADATA'}\")
    except Exception as e:
        print(f'{p}: not installed')
"
```

## 本项目对第三方的引用

本项目**未复制**任何第三方源代码。所有第三方能力均通过标准 import 使用。

文档中引用的外部链接（政府网站、行业机构等）仅作数据来源标注，不构成对内容的分发。

## 商标说明

- "Ego Lite" 为 Citro Labs 的产品名
- "Pi"、"Codex"、"Qoder"、"Antigravity"、"WorkBuddy"、"DeepSeek Harness" 等为各自所有者的商标
- 本项目对上述产品的提及仅为兼容性说明，不代表任何关联或背书

"ExpoFlow" 在本项目发布时于 GitHub / npm / PyPI 上未发现同名占用（核查日期 2026-12-04）。
**最终名称与商标可用性需在正式发布前完成专业核查，本项目不对此作法律保证。**

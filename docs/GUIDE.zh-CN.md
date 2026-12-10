# FuTseYi — 架构与开发指南

[English](GUIDE.md) | **简体中文**

一个使用原生 HTML、CSS、JavaScript 和 Python 构建的开源个人网站项目。**Source**（`FuTseYi/FuTseYi`）维护站点源码、文章、配置与构建脚本，构建生成可独立部署的静态产物 `_site/` 并自动发布到 [FuTseYi/FuTseYi.github.io](https://github.com/FuTseYi/FuTseYi.github.io)。

## 项目结构

```text
FuTseYi/
├── .github/workflows/    # PR 验证、贡献刷新、发布与 Profile 同步
├── assets/               # 样式、脚本、字体、图标与图片
├── docs/                 # 项目指南与博客编辑规范
├── posts/                # Markdown 文章（posts/<slug>/index.md + assets/）
├── scripts/              # 构建、索引、同步、校验脚本与发布仓库 README 模板
├── tests/                # 单元测试与 Playwright 浏览器冒烟测试
├── BLOG_INDEX.json       # 由文章元数据生成的编辑检索索引
├── contributions.json    # Git 跟踪的公开贡献数据快照
├── index.html            # 首页及站点 Canonical Origin
├── preview.py            # 本地预览及唯一构建入口
├── robots.txt            # 基础爬虫规则（构建时补全 Sitemap）
└── requirements*.txt     # Python 构建与测试依赖
```

## 技术栈

- **HTML / CSS / JavaScript**：无前端构建框架的静态页面、Swup 过渡、主题切换与 WebGL 氛围动效
- **Python / Markdown**：文章渲染、首页注入、RSS/Sitemap 生成与产物校验
- **Pagefind**：构建时生成静态站内搜索索引
- **GitHub GraphQL + GitHub Actions + GitHub App**：定时刷新贡献、同步 Profile README 与跨仓库发布

## 本地开发

需要 Python 3.10 或更新版本。在仓库根目录运行（Windows 可用 `py -3` 替代 `python`）：

```sh
python preview.py               # 启动本地预览：http://127.0.0.1:8765/
python preview.py --port 8766   # 指定端口
python preview.py --build-only  # 仅构建并校验可移植的 _site/，不启动服务
```

首次运行 `preview.py` 会自动创建 `.venv` 并安装 `requirements.txt` 中的依赖（需要联网）。保存源码会自动触发原子重建；构建失败时保留上一次正常预览。按 `Ctrl+C` 停止。

## 验证与测试

```sh
python -m unittest discover -s tests -t . -p "test_*.py" -v
python preview.py --build-only
python scripts/blog_index.py --check
```

涉及界面改动时，运行 Playwright 浏览器回归测试（依赖见 `requirements-dev.txt`，与 [validate.yml](../.github/workflows/validate.yml) 一致）：

```sh
python tests/browser_smoke.py
```

## 文章与索引

- 文章源码位于 `posts/<slug>/index.md`，配图放在同目录 `assets/` 下。
- 写作规范、元数据与事实核查标准见 [BLOG_GUIDELINES.md](BLOG_GUIDELINES.md)。
- 增删文章或修改元数据后，更新并校验 `BLOG_INDEX.json`：

```sh
python scripts/blog_index.py --write
python scripts/blog_index.py --check
```

`BLOG_INDEX.json` 是编辑检索索引，`contributions.json` 是公开贡献快照，两者均不同于构建时生成的 Pagefind 搜索索引。

## 元数据与构建管线

- **唯一 Origin 来源**：首页 `index.html` 的 `<link rel="canonical">` 定义公开域名，由 `scripts/site_metadata.py` 统一解析。
- **共享元数据**：`<title>`、`meta description`、`html lang`、头像与 `rel="me"` 的 X 链接自动复用为 OG/Twitter 标签、RSS 频道信息和博客标题后缀。Source 中 `SOCIAL-METADATA` 标记间保持为空，由构建器自动填充。
- **构建与校验**：`scripts/build.py` 生成 HTML、RSS 与 Sitemap；`scripts/site_build.py` 复制静态文件（含将 `scripts/PUBLISHED_README.md` 复制为 `README.md`）、调用 `scripts/contributions.py` 渲染贡献、补全 `robots.txt`、版本化 CSS/JS 并生成 Pagefind 索引；`scripts/verify.py` 统一校验 SEO 契约、RSS/Sitemap 与本地资源链接。

## 自动发布

```mermaid
sequenceDiagram
    autonumber
    actor Maintainer as Maintainer
    participant Source as Source main
    participant Refresh as Refresh Action
    participant API as GitHub GraphQL
    participant App as GitHub App
    participant Deploy as Publish Action
    participant Published as Published main
    participant Hosts as 静态托管

    opt 每月 1 日、15 日 UTC 01:17 或手动触发
        Maintainer->>Refresh: schedule / workflow_dispatch
        Refresh->>App: 申请 Source 写入 Token
        App-->>Refresh: Installation token
        Refresh->>API: 使用内置 GITHUB_TOKEN 查询
        API-->>Refresh: 公开贡献数据
        opt 贡献快照实际变化
            Refresh->>Source: App Bot 提交 contributions.json
        end
    end
    opt 日常代码或内容更新
        Maintainer->>Source: Push / merge
    end
    Source->>Deploy: 网站相关变更或手动触发
    Note over Deploy: 测试并离线生成唯一 _site/
    Deploy->>App: 申请 Published 写入 Token
    App-->>Deploy: Installation token
    opt 静态文件实际变化
        Deploy->>Published: App Bot 提交静态产物
        Published->>Hosts: 使用同一份文件部署
    end
```

- **[refresh-contributions.yml](../.github/workflows/refresh-contributions.yml)**：每月 1 日、15 日 UTC 01:17 定时或手动运行，仅在数据变化时提交 `contributions.json`。
- **[deploy.yml](../.github/workflows/deploy.yml)**：Source `main` 发生网站相关变更（忽略 `README.md`、`AGENTS.md`、`docs/**`）或手动触发时运行；执行单测、离线构建 `_site/`、写入 `build-info.json` 与 `vercel.json`，仅在静态文件实际变化时推送至 Published `main`。
- **[sync-readme.yml](../.github/workflows/sync-readme.yml)**：当 `index.html`、`posts/**` 或相关脚本变化时自动同步根 Profile `README.md`，与贡献刷新共用 `source-main-writes` 队列。
- **[validate.yml](../.github/workflows/validate.yml)**：PR 时运行单测、离线构建以及 Chromium/WebKit 浏览器冒烟测试，不触发发布。
- **凭据**：GitHub App `FuTseYi Site Automation` 安装在 Source 与 Published，仅在 Source 存储 `PUBLISH_APP_ID`（Variable）与 `PUBLISH_APP_PRIVATE_KEY`（Secret）。

## 相关文档

- [AGENTS.md](../AGENTS.md)：仓库工程原则与验证边界
- [BLOG_GUIDELINES.md](BLOG_GUIDELINES.md)：博客编辑与归档规范
- [LICENSING.md](../LICENSING.md)：代码（MIT）、内容（CC BY 4.0）与第三方许可说明

**Every line of code should justify its existence. Define once. Reuse everywhere.**

# FuTseYi

一个使用原生 HTML、CSS、JavaScript 和 Python 构建的开源个人网站项目。仓库维护站点源码、文章和构建工具，构建生成可独立部署的静态文件。

## 项目结构

```text
FuTseYi/
├── .github/workflows/  # 验证、贡献刷新、发布与 Profile 同步
├── assets/             # 样式、脚本、字体与图片
├── posts/              # Markdown 文章及其资源
├── scripts/            # 内容生成、索引、同步与校验
├── tests/              # 单元与浏览器回归测试
├── BLOG_INDEX.json     # 由文章元数据生成的编辑检索索引
├── contributions.json  # Git 跟踪的公开贡献数据快照
├── index.html          # 可直接维护的首页及站点 Origin
├── robots.txt          # 基础爬虫规则（构建时补全 Sitemap）
├── rss.xml             # 构建生成的全文订阅源（不跟踪）
├── preview.py          # 本地预览及唯一构建入口
└── requirements.txt    # Python 构建依赖
```

## 技术栈

- **HTML / CSS / JavaScript**：无前端构建框架的静态页面与交互
- **Python / Markdown**：文章生成、首页同步及构建验证
- **Pagefind**：构建时生成静态搜索索引
- **GitHub GraphQL**：查询公开贡献记录
- **GitHub Actions + GitHub App**：测试、刷新数据、同步 Profile 和跨仓库发布

## 本地开发

需要 Python 3.10 或更新版本。在 Source 根目录运行以下命令，启动本地预览：

```sh
python preview.py
```

打开 <http://127.0.0.1:8765/>；修改源码后刷新页面即可查看结果，结束时按 Ctrl+C。Windows 可使用 `py -3` 替代 `python`。只构建、运行测试或检查浏览器时，按 [PREVIEW.md](PREVIEW.md) 中对应步骤操作。

## 构建与发布

**Source**（本仓库）维护源码和构建流程。构建输出为 `_site/`，可直接部署到静态托管平台，无需 Python 运行时。本站的发布工作流将产物同步到 [FuTseYi.github.io](https://github.com/FuTseYi/FuTseYi.github.io)。发布仓库的 `README.md` 由 [PUBLISHED_README.md](PUBLISHED_README.md) 复制生成。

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

    opt 每月定时或手动刷新贡献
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

SEO 元数据以首页 Canonical 为唯一 Origin 来源，由 `scripts/site_metadata.py` 统一解析和映射。文章生成器负责 HTML、RSS、Sitemap；构建编排负责补全 robots.txt，并在 HTML 生成后统一版本化 CSS/JS。语义验证与最终产物验证分别检查索引契约和本地资源完整性。

共享元数据直接复用首页已有内容，不另设平行配置：`<title>` 提供站点名称，`meta description` 提供首页及 RSS 频道简介，`html lang` 提供语言，About 头像提供分享图片及其属性，标有 `rel="me"` 的 X 个人链接提供账号。Source 的 `SOCIAL-METADATA` 标记间留空，构建器完整生成 OG 与 Twitter 标签；不需手动同步各协议字段。文章保留各自的标题、简介、语言与 canonical，共享站点身份和默认图片；博客页面标题后缀、RSS、Sitemap 和 robots.txt 复用同一套站点数据。

贡献刷新独立运行：每月 **1 日、15 日 UTC 01:17** 定时执行，也可手动触发；只有数据变化时，才由 GitHub App Bot 提交 `contributions.json`。Source `main` 上的网站相关变更（包括 Bot 提交的贡献快照）会触发网站发布。仅修改根 README、架构说明、仓库指南、预览指南或博客编辑指南的提交会跳过构建。发布工作流也支持手动运行。构建只读取已提交的贡献快照，不调用 GraphQL；静态产物未变化时不会产生 Published 提交。Profile README 由独立的 [sync-readme.yml](.github/workflows/sync-readme.yml) 根据首页和文章元数据生成本仓库根 README，仅在内容变化时由 GitHub App Bot 提交。Profile README 同步和贡献刷新共用一个 GitHub Actions 队列，依次读取并更新 Source `main`。

## 文档

- [AGENTS.md](AGENTS.md)：仓库工程原则与修改、验证边界
- [PREVIEW.md](PREVIEW.md)：开发、构建、测试和自动发布操作
- [BLOG_GUIDELINES.md](BLOG_GUIDELINES.md)：博客编辑、研究与索引规范
- [LICENSING.md](LICENSING.md)：代码、内容及第三方素材的许可说明
- [PUBLISHED_README.md](PUBLISHED_README.md)：Published 仓库 README 的唯一来源

**Every line of code should justify its existence. Define once. Reuse everywhere.**

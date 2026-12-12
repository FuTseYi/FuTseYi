---
title: 把 GitHub 变成内容后台：HKUST-ELPA 的 Serverless 实践
date: 2026-10-19
tags: Serverless, Cloudflare Workers, GitHub Actions, Local-First
---

之前备考 ELPA 口语的时候，发现往届同学的回忆题和经验散落在各种群聊记录、文档和帖子里面，找起来费劲，练习也不方便。干脆自己整理成了一个开源题库网站：[HKUST-ELPA](https://hkust-elpa.vercel.app/)。

一开始我只是想写个能搜题、随机抽题、顺便记点笔记的静态页。做到后面觉得，如果只能自己手动改 JSON 更新题库，过阵子肯定荒废，于是就开始琢磨：**不搭传统数据库和管理后台，能不能靠静态站点加上 GitHub 原生流程，把社区投稿、审核和持续更新全跑起来？**

折腾完一套原生 JavaScript + Cloudflare Workers + GitHub Issues/Actions 的组合，也发了 [v1.0.0 正式版](https://github.com/FuTseYi/HKUST-ELPA/releases/tag/v1.0.0)。这篇记一下整个项目的架构、数据设计和踩过的坑。

## 技术选型：把个人数据和公共数据拆开

动手前我先把数据分成了两块：

- **公共内容**：题目、考试经历、相似问法、提示小问、备考经验和来源记录，这部分需要共享、审核和留痕。
- **个人数据**：每道题练到哪一步、自己的回答笔记、没写完的投稿草稿，这些只在自己设备上用，根本没必要建账号、传服务器。

分清楚之后，选型就顺理成章了：

| 层次 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | HTML / CSS / Vanilla JavaScript | 题库展示、筛选、计时与交互 |
| 站点托管 | Vercel / GitHub Pages | 部署同一套静态文件 |
| 投稿接口 | Cloudflare Workers | 接收和校验投稿、调用 GitHub API |
| 人机验证 | Cloudflare Turnstile | 服务端验证投稿请求 |
| 内容协作 | GitHub Issues / Pull Requests | 投稿队列、审核记录与版本化变更 |
| 自动化 | GitHub Actions | 导入数据、检查差异、创建 PR |
| 本地存储 | localStorage / sessionStorage | 个人学习数据与投稿草稿 |
| 测试 | Node.js Test Runner / Playwright | 逻辑检查与真实浏览器回归 |

前端没上任何框架，也没有打包构建步骤，把仓库拉下来起个静态 HTTP 服务就能直接跑。只有用户提交新投稿时，才会碰到 Cloudflare Worker 这条边缘接口。

## 两条数据链路

### 个人练习全留在本地浏览器

```text
静态题库 → 浏览器加载
              ↓
       搜索 / 筛选 / 抽题 / 计时
              ↓
         学习状态与笔记
              ↓
           localStorage
              ↓
        JSON 备份与恢复
```

刷题、抽题、计时、记笔记全在浏览器里完成，不用注册登录，也不会发请求到业务后端。

### 社区投稿走 GitHub 审核发布

```text
用户填写投稿
      ↓
Cloudflare Turnstile
      ↓
Cloudflare Worker
  ├─ 来源与字段校验
  ├─ 请求大小与限流检查
  └─ Turnstile 服务端验证
      ↓
GitHub Issue
submission:pending
      ↓
仓库所有者审核并标记
submission:approved
      ↓
GitHub Actions + 受信任的导入脚本
      ↓
验证 / 去重 / 关联已有题目
      ↓
自动生成数据 Pull Request
      ↓
人工 Review & Merge
      ↓
静态站点更新
```

这套链路的核心想法很简单：投稿进来只是多了一条待审核的 Issue，不会直接改线上题库。

## 用 GitHub 当内容后台

### Issue 直接充当投稿队列和溯源记录

通常做个投稿后台，少不了建表、写状态机、再画一套管理页。我直接拿 GitHub Issue 顶上了。

用户通过 Cloudflare Worker 校验后，Worker 会自动建一条带 `submission:pending` 标签的 Issue。里面同时放两部分内容：

1. **人眼好读的 Markdown 摘要**：题目、考试场次、来源一目了然，审核时直接扫就行。
2. **结构化的 `elpa-submission-v2` 数据块**：给后面的导入脚本解析用。Turnstile Token 只在 Worker 校验时用完即弃，不会写进 Issue。

省掉自建后台的同时，每道题天然带一个 GitHub Issue 链接，以后随时能反查这条内容是谁在什么时候投的、当时怎么审的。

### 打标签触发 Actions，自动提 PR 而不是直接上线

审核时我看一遍投稿准不准、重不重复、有没有隐私信息，确认没问题就给这条开着的 Issue 贴上：

```text
submission:approved
```

贴完标签，GitHub Actions 会拉起仓库里的导入脚本自动跑一遍：

```text
读取 Issue 事件
→ 校验结构化字段
→ 检查题目和校区、考试类型的关联
→ 识别重复记录及内容补充
→ 更新题库或考试出现记录
→ 执行自动化检查
→ 创建独立 PR
```

最后还是要我自己 Review 并 Merge 这个 PR，站点才会更新。仓库里的结构化数据文件才是线上题库本身，GitHub 负责把协作、审核和版本记录管起来。

### 文件白名单限制自动 PR 的改动范围

为了防止导入脚本哪天抽风改到不该动的文件，我加了一个差异检查脚本 `scripts/check-submission-diff.cjs`，强制要求自动生成的 PR 只能修改白名单里的题库和数据文件，绝对碰不到前端代码、工作流或部署配置。Issue 里的用户输入在 Worker 和导入脚本两头都会重新校验，不当作可执行内容处理。

## 数据设计里几个踩出来的细节

题库开始滚动更新后，最头疼的其实是后续改数据时把旧记录带崩。

### 稳定 ID：不能拿数组下标当题号

每道题都有固定的稳定 ID，按校区和考试类型分区：

```text
D-1   GZ Regular ELPA
F-2   GZ Fast Track
H-*   HK Regular ELPA
T-*   HK Fast Track
```

已有题目的 ID 永远不变，新导入的题目按原始 Issue 编号做确定性生成。这样就算以后调整题库排序、改筛选或归档旧题，用户存在本地的笔记和掌握状态也不会错位关联到别的题上。

### 把“考到了”和“补充问法”拆开

假设 A 同学考完回来反馈自己抽到了某道旧题，B 同学只是顺手给这道题补了两个新追问，这两件事显然不能都算成“又考了一次”。

所以投稿模型把意图拆成了两种：

| 意图 | 处理方式 | 是否增加出现次数 |
| --- | --- | --- |
| `encounter` | 记录一次新的考试经历 | 是 |
| `supplement` | 补充相似问法或提示小问 | 否 |

导入时会结合题目 ID、校区、考试类型和规范化后的英文题干去匹配原题，同时检查这条 Issue 有没有被导入过，避免重复记账。

### 来源和场次有依据才写

同学回忆的题目质量参差不齐：有的记得原版英文问法，有的是中文回忆再整理出来的英文练习题；整理日期也经常和实际考试日期对不上。所以我在数据结构里把题干、历史场次和来源说明分开存，核实过的场次才标学期和阶段，没核实的就留空不瞎猜。

## Local-First：不搞账号系统

个人练习数据本来就不需要上云，我直接让用户在浏览器里完成全套操作：按校区/类型/场次/状态筛选、随机抽题配准备与陈述倒计时、标“未练 / 练习中 / 已掌握”、写 Markdown 笔记。

数据存在 `localStorage` 里，顺手做了 JSON 导入导出，部分浏览器还支持同步到本地文件夹。因为 Vercel 和 GitHub Pages 域名不同，两边的 `localStorage` 是隔离的，留一个显式的备份恢复按钮刚好解决跨端和换域名迁移的问题。没写完的投稿草稿则放在 `sessionStorage` 里，刷新当前标签页不丢，提交完自动清掉。

## 用 Cloudflare Worker 守住投稿入口

浏览器不能直接拿 GitHub Token 写仓库，所以所有投稿请求都先打到 Cloudflare Worker，GitHub Token 和 Turnstile Secret 放在 Worker Secrets 里。接口上做了这些限制：

| 检查 | 具体实现 |
| --- | --- |
| 来源校验 | 仅允许配置的两个生产 Origin |
| 人机验证 | Turnstile 服务端验证 Token、hostname 和 action |
| 数据格式 | 字段约束、内容长度及 JSON 请求体校验 |
| 请求大小 | 24 KiB 上限 |
| 频率限制 | 每 IP、每边缘位置每 60 秒最多 3 次 |
| 服务控制 | 显式的关闭、测试和公开模式 |
| 权限隔离 | Worker 只创建待审核 Issue，不直接写入正式题库 |

Turnstile 校验一定放在 Worker 服务端做，不信任前端状态；后面 GitHub Actions 导入时还会再校一遍数据结构。

## 测试与修过的两个真实 Bug

一开始觉得小项目手动点几下就行，改了几轮 UI 之后发现根本靠不住，还是把自动化测试补上了。

逻辑层直接用 Node.js 内置的 Test Runner 覆盖题库数据、投稿校验、Worker 行为和导入脚本：

```bash
npm run check
npm test
```

页面层用 Playwright + Chromium 跑了八种视口宽度的回归：

```text
320 / 375 / 390 / 430
700 / 768 / 1024 / 1280 px
```

除了查布局溢出，也会把筛选、抽题、计时、笔记、备份恢复和投稿表单整条走一遍（测试环境会隔离外部验证和真实投稿，不会往线上仓库灌测试 Issue）。

写回归测试的过程中顺手揪出过两个挺隐蔽的问题：

- **排序和复制对不上**：Fast Track 按反馈热度排序后，页面排第一的题和点复制出来的题号不一致，排查发现两处读了不同的排序来源。最后没有重编号题库，而是让复制逻辑直接复用页面的显示顺序，再补了 Playwright 用例锁住。
- **跨校区投稿残留旧关联**：从某道题的分享链接点进投稿表单后，如果用户在表单里切了校区，原来带过来的关联题号其实已经不合法了。改成前端切校区时清空不兼容的关联，导入脚本那边也再核对一遍校区和题目的对应关系。

两个问题单看单个函数都挑不出毛病，把整条交互串起来跑才露出来。

## 发布与维护

代码过完 GitHub Actions 检查合进 `main`，Vercel 和 GitHub Pages 会自动同步部署（留两个入口互为备份），Cloudflare Worker 这边独立更新。发完 [v1.0.0](https://github.com/FuTseYi/HKUST-ELPA/releases/tag/v1.0.0) 之后，日常补题就靠小步 PR 滚动合入，不用每次都切新版本。

回过头看，这套拆法把每块活都交给了现成趁手的工具：

```text
Vanilla JavaScript  → 个人练习与页面交互
Cloudflare Workers  → 可信投稿入口
GitHub Issues       → 社区内容收集与来源记录
GitHub Actions      → 受控的数据导入
Pull Requests       → 代码与内容审核
Vercel / Pages      → 静态发布
```

对这类读多写少的校园工具和社区题库来说，不用养常驻服务器、不用维护账号和数据库，一个人也能轻松长期维护下去。

## 项目与参考资料

- [HKUST-ELPA 在线网站](https://hkust-elpa.vercel.app/)
- [GitHub 开源仓库](https://github.com/FuTseYi/HKUST-ELPA)
- [v1.0.0 初始正式版](https://github.com/FuTseYi/HKUST-ELPA/releases/tag/v1.0.0)
- [Cloudflare Worker 投稿接口](https://github.com/FuTseYi/HKUST-ELPA/blob/v1.0.0/worker/src/index.js)
- [GitHub Actions 投稿审核工作流](https://github.com/FuTseYi/HKUST-ELPA/blob/v1.0.0/.github/workflows/approved-submission.yml)
- [结构化投稿 v2 数据规范](https://github.com/FuTseYi/HKUST-ELPA/blob/v1.0.0/docs/submission-v2-spec.md)
- [Playwright 浏览器回归测试](https://github.com/FuTseYi/HKUST-ELPA/blob/v1.0.0/tests/mobile-browser-smoke.cjs)

---

*Built with Passion. Shared with Everyone.*

*为爱发电 · 开源共建 · 互帮互助*

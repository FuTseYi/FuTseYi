---
title: 免费域名注册与重定向实践：Yunamo × Cloudflare
date: 2026-12-16
tags: Cloudflare, Cloudflare Pages, DNS, Yunamo
---

刷 X 看到[这篇帖子](https://x.com/Jonnyhlkw/status/2133109888100581488)，顺手去 Yunamo 注册了四个免费域名（`.loc.cc` 和 `.cmd.page`），全部做成个人主站 [www.futseyi.com](https://www.futseyi.com/) 的备用跳转入口，不动现有的 GitHub Pages 配置。

实际接 Cloudflare 时发现这两种后缀走的不是同一套方案，中间还踩了个「拉平 @ CNAME」的坑，下面把两套 302 重定向配置记下来。

## 为什么分成两种接法

原本想把域名全托管到 Cloudflare DNS 统一配跳转，但 Cloudflare 添加独立区域时会校验 Public Suffix List（PSL）：`.loc.cc` 可以直接走独立区域激活，`.cmd.page` 不在 PSL 里，添加站点时直接被拒绝了。

光加 CNAME 没法返回 HTTP 302，最后拆成了两种做法：`.loc.cc` 交给 Cloudflare 管，`.cmd.page` 留在 Yunamo 管 DNS，靠 Cloudflare Pages 的自定义域做跳转。

## `.loc.cc`：Cloudflare DNS + Redirect Rules

以我的 `futseyi.loc.cc` 为例，先在 Cloudflare 添加站点（Free 套餐），拿到分配的两条 NS 后，去 Yunamo 的 DNS 管理页切为「自定义 NS」填进去（下面是我这边分到的地址，实际以 Cloudflare 控制台为准）：

```text
savanna.ns.cloudflare.com
trey.ns.cloudflare.com
```

保存后回 Cloudflare 触发检查，等区域激活。

接着在 Cloudflare DNS 里加两条开启代理的占位 A 记录：

| 类型 | 名称 | 内容 | 代理状态 |
| --- | --- | --- | --- |
| A | `@` | `192.0.2.1` | Proxied |
| A | `www` | `192.0.2.1` | Proxied |

`192.0.2.1` 是 Cloudflare 文档给的纯重定向占位地址，开启代理后请求直接在边缘被规则接管。

然后进 **Rules → Redirect Rules** 建一条静态重定向规则：

| 参数 | 配置 |
| --- | --- |
| 名称 | Personal Website Redirect |
| 匹配条件 | All incoming requests |
| 类型 | Static |
| 目标 URL | `https://www.futseyi.com/` |
| 状态码 | 302 Temporary Redirect |
| 保留查询字符串 | 否 |

这里用 302 而不是 301，方便以后把其中某个域名拆出去跑独立项目。

## `.cmd.page`：Yunamo DNS + Cloudflare Pages

主站 GitHub Pages 已经绑了 `www.futseyi.com`，不想动原配置；Yunamo 后台的回源设置里也没有原生 URL 重定向；Cloudflare Workers 自定义域又要求域名托管在 Cloudflare DNS。最后选了 Cloudflare Pages，直接上传静态目录就行，不用建仓库，也能用外部 DNS 的 CNAME 绑自定义域。

本地建一个只有两个文件的目录，起名 `web-redirect`，直接拖进 Cloudflare Pages 部署，拿到 `https://web-redirect.pages.dev/`：

```text
web-redirect/
├── _redirects
└── index.html
```

`_redirects`（无扩展名）：

```text
/* https://www.futseyi.com/ 302
```

`index.html` 当作后备页：

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="robots" content="noindex, follow">
    <link rel="canonical" href="https://www.futseyi.com/">
    <title>FuTseYi (Shine)</title>
</head>
<body>
    <a href="https://www.futseyi.com/">Visit my personal website</a>
</body>
</html>
```

部署完进这个 Pages 项目的 **Custom domains**，把三个 `.cmd.page` 域名（`futseyi.cmd.page`、`shine.cmd.page`、`sudo.cmd.page`）依次加进去，选保留现有 DNS 提供商，再到 Yunamo 对应的域名管理页各加一条 CNAME：

| 类型 | 名称 | 内容 | TTL | CDN |
| --- | --- | --- | --- | --- |
| CNAME | `@` | `web-redirect.pages.dev` | 3600 秒 | 仅 DNS |

Cloudflare 引导页可能会提示记录名填 `futseyi`、`shine` 或 `sudo`（它把 `cmd.page` 当成了父域），但在 Yunamo 里已经进到了单个域名的管理页，直接填 `@` 就行，填前缀会变成 `futseyi.futseyi.cmd.page`。

## 踩坑：关掉「拉平 @ CNAME」

三个 CNAME 配完后，Pages 自定义域一直卡在待 DNS 验证。翻了下 Yunamo 的 DNS 设置，发现默认开着「拉平 @ CNAME」：

- **开启**：对外返回 A/AAAA 记录，Cloudflare 检不到 CNAME。
- **关闭**：由父区直接发布 CNAME，走父区 DNSSEC。

关掉这个开关，等同步完成后用 PowerShell 确认解析已经返回指向 `web-redirect.pages.dev` 的 CNAME：

```powershell
Resolve-DnsName futseyi.cmd.page -Type CNAME
Resolve-DnsName shine.cmd.page -Type CNAME
Resolve-DnsName sudo.cmd.page -Type CNAME
```

再回 Pages 重新点一下验证，三个域名的状态和 HTTPS 证书很快就都变成 `Active` 了。

## 最终链路和验证

```text
futseyi.loc.cc ──── Cloudflare DNS / Redirect Rules ──┐
                                                      │
futseyi.cmd.page ──┐                                  ├── www.futseyi.com
shine.cmd.page ────┼── Cloudflare Pages / 302 ────────┘
sudo.cmd.page ─────┘
```

用 `curl` 把五个地址测一遍：

```powershell
$domains = @(
    "web-redirect.pages.dev",
    "futseyi.loc.cc",
    "futseyi.cmd.page",
    "shine.cmd.page",
    "sudo.cmd.page"
)
foreach ($domain in $domains) {
    Write-Host "`n--- $domain ---"
    curl.exe -IL --max-redirs 5 "https://$domain/"
}
```

五个地址都正常返回 `302` 和 `Location: https://www.futseyi.com/`，跟随跳转正常打开主站。

Yunamo 会定期校验免费域名的可用性和联系邮箱，正常的 3xx 跳转符合要求，别长期失效就行。

## 附：域名与账号备忘

| 域名 | 接入方式 | 注册账号前缀 |
| --- | --- | --- |
| [futseyi.loc.cc](https://futseyi.loc.cc/) | Cloudflare DNS + Redirect Rules | `tseyiglobal` |
| [futseyi.cmd.page](https://futseyi.cmd.page/) | Yunamo DNS + Cloudflare Pages | `tseyilink` |
| [shine.cmd.page](https://shine.cmd.page/) | Yunamo DNS + Cloudflare Pages | `futseyi` |
| [sudo.cmd.page](https://sudo.cmd.page/) | Yunamo DNS + Cloudflare Pages | `tseyicontact` |

## 参考资料

- [Cloudflare — Redirect one domain to another](https://developers.cloudflare.com/fundamentals/manage-domains/redirect-domain/)
- [Cloudflare Pages — Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/)
- [Cloudflare Pages — Redirects](https://developers.cloudflare.com/pages/configuration/redirects/)
- [Cloudflare Pages — Custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/)
- [Cloudflare — CNAME flattening](https://developers.cloudflare.com/dns/cname-flattening/)
- [Yunamo 域名使用状态及邮箱有效性校验公告](https://www.nodeloc.com/t/121893)

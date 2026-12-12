---
title: Cloudflare Email Routing：自有域名邮件转发实践
date: 2026-10-14
tags: Cloudflare, Email Routing, Email
---

一直想给自己的域名配几个对外邮箱地址，但平时收信我习惯全放在 Outlook 里管，也不想为此买企业邮箱或者自己搭邮件服务器。对我来说，只要别人往我的域名邮箱发信时能自动转到 Outlook 就够了。

最后用了 [Cloudflare Email Routing](https://developers.cloudflare.com/email-service/)，免费、不用搭服务器，配完拿别的邮箱测了一轮收信，转发很稳。下面把整套配置过程和几个容易踩的细节记下来。文中邮箱和域名统一用 `example.com` 代替。

## 原理和前提

这套转发的链路很直接：发件人发给 `me@example.com` 这类地址，Cloudflare 收到后按规则直接转进已经验证过的 Outlook 收件箱，邮件存储、分类和搜索都继续在 Outlook 里完成。

顺带提一句，它只负责把来信转过来，没有独立收件箱，在 Outlook 里直接点回复时默认还是用原来的 Outlook 地址发信；我现阶段只需要收信，这样反而省事。以后要是想换主邮箱，也只需要在 Cloudflare 改一下转发目标就行，对外地址不用变。

开始前只需要准备三样东西：

1. 一个已经托管在 Cloudflare、DNS 状态为 `Active` 的域名。
2. 对应的 Cloudflare 账号。
3. 一个日常用的 Outlook 邮箱。

如果这个域名以前接过 Microsoft 365、Google Workspace 之类需要收信的服务，先别动现有的 MX 记录，不然原来的收信会断。我这个域名之前没配过邮箱，可以直接启用。

## 配置过程

### 1. 启用 Email Routing 并确认 DNS

登录 [Cloudflare Dashboard](https://dash.cloudflare.com/)，进入对应域名的 **Email / 电子邮件服务 → Email Routing / 邮件路由**，点启用。

启用时 Cloudflare 会自动把所需的 DNS 记录同步好，不用一条条手敲。主要看这三类记录有没有生效：

| 记录类型 | 用途 | 留意点 |
| --- | --- | --- |
| `MX` | 把入站邮件交给 Cloudflare 处理 | 直接用 Cloudflare 自动生成的记录和优先级 |
| `TXT (SPF)` | 声明发信/转发授权 | 同一个域名下如果原本就有 `v=spf1` 记录，要合并，不要再多加一条冲突的 |
| `TXT (DKIM)` | 邮件认证 | 按控制台提示保持同步即可 |

看到域名状态变成 `Enabled` / `Ready`、DNS 页面里已经有 Cloudflare 的 MX 记录后，这一步就算通了。不过光启用路由还收不到信，必须接着配目标邮箱和转发规则。

### 2. 添加并验证 Outlook 目标邮箱

进 **Destination Addresses / 目标地址 → Add destination address / 添加目标地址**，填自己的 Outlook 邮箱。

提交后 Cloudflare 会往 Outlook 发一封标题类似下面的验证信：

```text
[Action required] Verify your Email Routing address
```

去 Outlook 点里面的 **Verify email address**，回控制台刷一下确认状态变成 `Verified`。**这一步一定要先做完**，我配的时候如果没验证就直接建规则，会报 `Destination address is not verified`。

### 3. 创建四个自定义地址

进 **Routing Rules / 路由规则 → Create routing rule / 创建路由规则**。填三项就行：

- **电子邮件匹配模式**：只填 `@` 前面的前缀，比如 `me`
- **域名**：选自己的域名
- **操作**：选 **发送到电子邮件**，目标选刚刚验证好的 Outlook 地址（纯转发不用选 `发送到 Worker`）

我按平时会用到的场景建了四个地址，全部转到同一个 Outlook 收件箱：

| 示例地址 | 用途 |
| --- | --- |
| `me@example.com` | 个人数字身份与名片 |
| `contact@example.com` | 正式联系、简历与求职 |
| `hello@example.com` | 个人网站、日常交流 |
| `research@example.com` | 学术与科研合作 |

创建完确认四条规则都是 `Active` / `已启用`。地址够用就行，没有再多建一堆意思差不多的别名。

### 4. 关掉 Catch-all

`Catch-all` 会把发往任何未定义前缀（比如 `random@example.com`）的邮件都收进来，看着方便，但很容易招垃圾邮件。我把 **Catch-all 保持关闭**，只收上面明确建好的四个地址。

## 测试收信

规则显示 `Active` 之后，我用其他邮箱分别给其中两个自定义地址发了测试邮件，去 Outlook 核对发件人、主题和正文都正常收到才算配完。如果收件箱里没看到，可以顺手翻一眼垃圾邮件箱和 Cloudflare 的邮件活动日志；Outlook 这边不需要改任何收件设置，照常收信就行。

## 参考资料

- [Cloudflare Email Service 文档](https://developers.cloudflare.com/email-service/)
- [Cloudflare：开始配置邮件路由](https://developers.cloudflare.com/email-service/get-started/route-emails/)
- [Cloudflare：邮箱地址与转发规则](https://developers.cloudflare.com/email-service/configuration/email-routing-addresses/)
- [Cloudflare：邮件路由 DNS 配置](https://developers.cloudflare.com/email-service/configuration/domains/)
- [Cloudflare：邮件处理流程](https://developers.cloudflare.com/email-service/concepts/email-lifecycle/)

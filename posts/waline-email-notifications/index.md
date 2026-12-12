---
title: Waline 邮件通知配置：iCloud 与 Gmail
date: 2025-10-12
tags: Waline, Email, iCloud, Gmail
---

给博客配完 Waline 评论之后，顺手把邮件通知也接上了，这样有人留言或回复时不用老去后台翻。我分别试过 iCloud 和 Gmail 两种发信方案，环境变量都在 Vercel 里改完重新部署就行，把具体参数和几个避坑点记一下。

![2025-10-12_21-48-58.png](assets/20251012214915497.jpg)

![2025-10-12_21-46-08.png](assets/20251012214611993.jpg)

## iCloud 邮箱配置

| 参数 | 示例 | 说明 |
| --- | --- | --- |
| `SMTP_HOST` | `smtp.mail.me.com` | iCloud SMTP 服务器 |
| `SMTP_PORT` | `587` | 使用 587 端口（STARTTLS） |
| `SMTP_SECURE` | `false` | 587 端口必须填 `false` |
| `SMTP_USER` | `user@example.com` | iCloud 邮箱地址 |
| `SMTP_PASS` | 应用专用密码 | 不能填 Apple ID 登录密码 |
| `SITE_NAME` | 你的网站名称 | 邮件里显示的站点名 |
| `SITE_URL` | `https://你的站点域名.com` | 邮件里的站点链接 |
| `AUTHOR_EMAIL` | `user@example.com` | 接收新评论通知的博主邮箱 |
| `SENDER_NAME` | 博客通知 | 发件人显示名称 |
| `SENDER_EMAIL` | `user@example.com` | 发件人地址 |

`SMTP_PASS` 必须用 Apple 的**应用专用密码**：登录 [Apple ID 账户页面](https://appleid.apple.com/)（需已开启双重认证），生成一个专门给 Waline 用的密码填进去。

![](assets/20251012213948306.jpg)

这里最容易踩的坑是端口和 `SMTP_SECURE` 配反：587 端口走的是 STARTTLS，**一定要把 `SMTP_SECURE` 设为 `false`**，否则会报 `wrong version number`；465 端口虽然对应 `SMTP_SECURE=true`，但在部分云平台上容易连接超时，直接用 587 省心很多。

## Gmail 邮箱配置

Waline 底层用 Nodemailer，配 Gmail 可以直接指定 `SMTP_SERVICE=Gmail`，省掉手填 host 和端口：

| 参数 | 示例 | 说明 |
| --- | --- | --- |
| `SMTP_SERVICE` | `Gmail` | 直接调用 Nodemailer 内置配置 |
| `SMTP_USER` | `user@example.com` | Gmail 邮箱地址 |
| `SMTP_PASS` | 应用专用密码 | 需在 Google 账户里单独生成 |
| `SITE_NAME` | 网站名称 | 邮件里显示的站点名 |
| `SITE_URL` | `https://你的站点域名.com` | 邮件里的站点链接 |
| `AUTHOR_EMAIL` | `user@example.com` | 接收新评论通知的博主邮箱 |

同样在开启两步验证后，到 Google 的 [应用专用密码页面](https://myaccount.google.com/apppasswords) 生成一串密码填进 `SMTP_PASS`。

![2025-10-12_21-43-49.png](assets/20251012214354595.jpg)

## 环境变量参考

```bash
# iCloud（587 端口 + STARTTLS）
SMTP_HOST=smtp.mail.me.com
SMTP_PORT=587
SMTP_SECURE=false
SMTP_USER=user@example.com
SMTP_PASS=你的应用专用密码
SITE_NAME=MyBlog
SITE_URL=https://myblog.com
AUTHOR_EMAIL=user@example.com
SENDER_NAME=MyBlog通知
SENDER_EMAIL=user@example.com

# Gmail
SMTP_SERVICE=Gmail
SMTP_USER=user@example.com
SMTP_PASS=你的Gmail应用专用密码
SITE_NAME=MyBlog
SITE_URL=https://myblog.com
AUTHOR_EMAIL=user@example.com
```

## 部署验证

在 Vercel 填完环境变量后记得手动 **Redeploy** 一次才会生效。测试时用**非博主邮箱**去文章底下留一条评论，看博主邮箱有没有收到提醒；如果发信日志正常但收件箱看不到，去垃圾邮件里捞一下加白名单即可。

---
title: Windows 代理环境下 OneDrive 登录异常排查
date: 2026-09-24
tags: OneDrive, Windows, Proxy, Troubleshooting
---

在 Windows 下挂代理时，碰到了一个很烦的情况：浏览器打开微软官网完全正常，但 OneDrive 就是登不上去。

折腾了一圈才想起来是 UWP / AppContainer 网络隔离的锅。Windows 默认禁止这类应用访问本机回环地址，而本地代理就监听在回环上，所以浏览器能正常走代理，到了走系统认证流程的微软应用就卡住了。

我用的是 Clash Verge，自带 UWP 环回豁免工具，按下面几步处理完就正常了：

1. 打开 Clash Verge，找到 UWP 工具入口，启动 **AppContainer Loopback Exemption Utility**。
2. 在列表里勾选 **工作或学校帐户** 和 **邮件和日历**。
3. 点击 **Save Changes** 保存。
4. 关掉 OneDrive 重新打开，再试一次登录。

这里最关键的一项其实是 **工作或学校帐户**，它对应的包名是：

```text
Microsoft.AAD.BrokerPlugin
```

微软系的登录并不是全由 OneDrive 主程序自己完成的，弹窗和身份验证这一步会交给系统的账号认证组件去跑。如果只折腾 OneDrive 本体，漏掉这个组件，登录流程还是会卡住。把它和“邮件和日历”一起加进回环豁免、重启应用之后，登录就能顺畅走代理了。

---
title: Clash Verge 校园网代理连接异常排查
date: 2026-09-24
tags: Clash Verge, Network, Proxy
---

同一台电脑、同一份 Clash Verge 配置，连手机热点时代理节点都好好的，切回校园网之后突然大面积连不上。

当时先确认了一下基本情况：

- 连手机热点，代理节点正常。
- 连校园网且关掉代理，国内网站能正常打开。
- 连校园网打开 Clash Verge（**TUN 关闭、系统代理开启**），不少节点直接报错。

翻日志的时候看到一条类似的记录：

```text
[TCP] dial DIRECT (match RuleSet/cn)
127.0.0.1:9397 --> p207-ckdatabase.icloud.com.cn:443
error: dial tcp 36.110.170.240:443:
connectex: A socket operation was attempted to an unreachable network
```

这条日志本身命中的是 `RuleSet/cn` 的直连（`dial DIRECT`），说明校园网这边在切换网络后的路由或出口上就有异常；再加上手机热点下同一批节点能正常连，基本排除了订阅失效的可能。我之前在校园网也折腾过 TUN 模式和 UWP 环回工具，一开始怕是配置改乱了，但忍住没去重置全部规则。

最后管用的操作反而很直接：切到校园网之后，**完全退出 Clash Verge**，再重新启动客户端，等节点和连接状态重新加载出来。

重启之后，一批节点就恢复正常了。虽然校园网下可用的节点还是比手机热点少一些，但至少能正常用了。遇到从热点切校园网后节点大面积连不上的情况，先别急着刷订阅或重置配置，彻底退出客户端重开往往更直接。

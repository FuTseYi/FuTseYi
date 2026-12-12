---
title: Codex Browser 与 Computer Use 网络异常排查
date: 2026-09-26
tags: Codex, Proxy, Troubleshooting
---

用 Codex 桌面端的 Browser 和 Computer Use 功能时，遇到一个奇怪的网络报错：平时开着 Clash Verge 上网、查资料都没问题，但一跑自动化任务就发不出请求，直接报：

```text
nodeRepl.fetch request failed
```

一开始我还以为是 Codex 服务挂了或者浏览器环境出了问题。后来反应过来，我当时 Clash Verge 只开了系统代理，没开 TUN 模式。

普通浏览器会按系统代理走流量，但桌面应用里拉起来的独立进程或自动化组件不一定认系统代理——所以才会出现浏览器正常访问、Codex 这边却 fetch 失败的反差。

最后解决起来也很简单：直接在 Clash Verge 里把 **TUN 模式**打开，让虚拟网卡直接接管流量，再重新跑一遍 Browser / Computer Use，`nodeRepl.fetch request failed` 就消失了，功能也恢复正常。

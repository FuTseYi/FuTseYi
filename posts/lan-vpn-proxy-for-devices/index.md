---
title: 通过局域网主机共享代理：以 Jetson 为例
date: 2025-07-10
tags: Network, Proxy, Jetson
---

Jetson 这类开发板默认不会继承同一局域网下 Windows 主机的代理规则，装包、拉代码或者连外网服务都很麻烦。直接把主机的代理端口开放给局域网、再给 Jetson 配好指向，就能共用同一套代理。

## 主机端代理设置

先在 Windows 主机查一下当前的局域网 IP（注意 DHCP 环境下可能会变）：

```bash
ipconfig
```

记录主机的 IPv4 地址和代理端口，比如我这边是：

- 主机 IP：`192.168.3.68`
- 代理端口：`10809`（HTTP）或 `10808`（SOCKS5）

### 确认代理允许局域网访问

在 PowerShell 里查端口监听情况：

```powershell
netstat -ano | findstr "10809"
```

如果输出里是 `0.0.0.0:10809` 或 `192.168.3.68:10809`，说明已经对局域网开放；如果只有 `127.0.0.1:10809`，说明只监听本机，需要改代理配置：

- 手动改配置文件的话，把 `bind-address` 或 `listen` 改成 `0.0.0.0:10809`（或只绑局域网地址 `192.168.3.68:10809`）。
- 我用的是 v2ray 代理，直接在“参数设置”里打开允许局域网连接，然后重启代理服务即可。

![2025-07-08_20-29-09.png](assets/20250708202937664.png)

### 用防火墙只放行 Jetson 的 IP

端口对局域网敞开后，可以在 Windows 防火墙里限制只放行 Jetson 的 IP（假设为 `192.168.3.170`）访问 `10808` 和 `10809`。以管理员权限打开 PowerShell 执行：

```powershell
# 允许 Jetson (192.168.3.170) 访问 HTTP 代理端口 10809
New-NetFirewallRule -DisplayName "Allow_Jetson_HTTP" -Direction Inbound -LocalPort 10809 -Protocol TCP -RemoteAddress 192.168.3.170 -Action Allow
# 允许 Jetson 访问 SOCKS5 代理端口 10808
New-NetFirewallRule -DisplayName "Allow_Jetson_SOCKS5" -Direction Inbound -LocalPort 10808 -Protocol TCP -RemoteAddress 192.168.3.170 -Action Allow
```

检查规则有没有建好：

```powershell
Get-NetFirewallRule -DisplayName "Allow_Jetson_*" | Format-Table DisplayName,Enabled,Action,Direction,RemoteAddress
```

正常会输出：

```text
DisplayName        Enabled Action Direction RemoteAddress
-----------        ------- ------ --------- -------------
Allow_Jetson_SOCKS5   True Allow  Inbound   192.168.3.170
Allow_Jetson_HTTP     True Allow  Inbound   192.168.3.170
```

## Jetson 端代理配置

### 1. 系统全局配置

- **图形界面**：进 Ubuntu 的“设置 → 网络 → 网络代理”，切到“手动”，把 HTTP/HTTPS 代理填成 `192.168.3.68:10809`。这种方式只管浏览器等桌面程序，终端不会跟着走。
- **全局环境变量**：想让 `apt`、`curl` 等终端命令统一走代理，用管理员权限编辑 `/etc/environment`，加上：

```bash
http_proxy="http://192.168.3.68:10809"
https_proxy="http://192.168.3.68:10809"
no_proxy="localhost,127.0.0.1"
```

光执行 `source /etc/environment` 有时候不会同步到所有已打开的会话，改完直接重启一次 Jetson 最省事。

### 2. 终端临时代理与 Git 代理

不想改全局，只在当前终端会话生效：

```bash
export http_proxy=http://192.168.3.68:10809
export https_proxy=http://192.168.3.68:10809
```

单独给 Git 配代理和取消代理：

```bash
git config --global http.proxy http://192.168.3.68:10809
git config --global https.proxy http://192.168.3.68:10809

# 取消代理
git config --global --unset http.proxy
git config --global --unset https.proxy
```

## 验证是否生效

在 Jetson 终端显式指定代理测一下连通性，返回 `HTTP/2 200` 就说明主机端口通了：

```bash
curl -x http://192.168.3.68:10809 -I https://www.google.com
```

再不加 `-x` 直接测全局环境变量有没有生效：

```bash
curl -v http://www.google.com
```

输出里能看到 `Connecting to 192.168.3.68:10809...` 就说明终端已经自动走上主机代理了。

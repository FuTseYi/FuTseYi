---
title: Ollama 远程部署与 Chatbox 连接
date: 2025-06-11
tags: Chatbox, Ollama, LLM
---

![](assets/image.gif)

## 在服务器上安装并用 systemd 管理 Ollama

服务器直连下载慢的话，建议直接在本地从 GitHub Release 下好压缩包传到服务器解压。我的 Ubuntu 服务器是 `x86_64`，下的是 `ollama-linux-amd64.tgz`（不确定架构可以先跑 `uname -a` 看一眼）。

1. 建一个安装目录并解压：

```bash
mkdir -p /home/user/fxy-ollama
tar -xzvf ollama-linux-amd64.tgz -C /home/user/fxy-ollama
```

2. 写一份 systemd 服务配置（把 `User` 和路径替换成你自己的用户名与目录）：

```bash
sudo tee /etc/systemd/system/ollama.service > /dev/null <<EOF
[Unit]
Description=Ollama Server
After=network.target

[Service]
User=kairos
ExecStart=/home/user/fxy-ollama/bin/ollama serve
WorkingDirectory=/home/user
Restart=always
RestartSec=3
Environment="OLLAMA_HOST=0.0.0.0"
# 可选资源限制
# MemoryLimit=4G
# CPUQuota=80%

[Install]
WantedBy=multi-user.target
EOF
```

3. 启动并设置开机自启：

```bash
sudo systemctl daemon-reload
sudo systemctl start ollama
sudo systemctl enable ollama
```

平时常用的几个管理命令：

```bash
sudo systemctl status ollama    # 查看运行状态
sudo journalctl -u ollama -f    # 实时看日志
sudo systemctl stop ollama      # 停止服务
sudo systemctl restart ollama   # 重启服务
```

## 用 Chatbox 连接远程 Ollama

1. 如果是通过官方安装或已有 `ollama.service`，用 `systemctl` 补上远程监听和跨域环境变量：

```bash
sudo systemctl edit ollama.service
```

在 `[Service]` 下加上这两行保存退出：

```ini
[Service]
Environment="OLLAMA_HOST=0.0.0.0"
Environment="OLLAMA_ORIGINS=*"
```

重新加载并重启服务：

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

2. 在防火墙放行 Ollama 默认的 `11434` 端口：

```bash
sudo ufw allow 11434/tcp
```

3. 验证并填入 Chatbox：

在服务器上跑 `ip a` 拿到内网 IP（例如 `192.168.XX.XX`），然后在 Windows 终端测试接口是否通：

```bash
curl http://192.168.XX.XX:11434/api/tags
```

能返回 Ollama 的模型列表就说明通了。最后打开 Chatbox，模型提供方选 **Ollama API**，API 域名填 `http://192.168.XX.XX:11434` 即可。

---
title: Claude Desktop 第三方模型接入：CC Switch 配置实践
date: 2026-04-30
tags: Claude Desktop, CC Switch, DeepSeek, LLM
---

想让 Claude Desktop 也能像 Claude Code 一样，通过 ccswitch 切不同的第三方模型 API 用。主要参考了 LINUX DO 上 sandleft 佬的这篇教程：[《如何用功能更强大更美观的 claude 桌面端替代 cli 还能随意切换模型？》](https://linux.do/t/topic/2032344)。

原教程把核心思路讲得很明白：**让 Claude Desktop 通过官方 3P Gateway 连到 ccswitch 的本地路由，再由 ccswitch 转发给当前选中的 Provider。** 不过我实际照着配的时候还是踩了几个坑，尤其是：

```text
Gateway returned HTTP 400
Gateway returned HTTP 404
requestUrl: http://127.0.0.1:15721/v1/models
```

下面把整条链路和实际跑通的步骤重新理一遍。

## 先分清两套链路

刚开始我最容易搞混的一点是，**Claude Desktop 和 Claude Code / VS Code 插件走的不是同一条路**：

- **Claude Desktop**：`Claude Desktop → http://127.0.0.1:15721（ccswitch 本地路由）→ 当前 Provider → 第三方 API`
- **Claude Code / VS Code 插件**：直接读 ccswitch 写入的 `ANTHROPIC_BASE_URL`、`ANTHROPIC_AUTH_TOKEN` 和模型配置，直连当前 Provider。

所以关掉 ccswitch 本地路由后，VS Code 里的 Claude 插件照样能用；但只要想用 Claude Desktop，就必须让 ccswitch 本地路由保持开启。

## 1. 先在 ccswitch 开本地路由

先确保 ccswitch 里已经配好可用的第三方 Provider，然后到本地路由页面确认几项状态：

```text
本地路由：运行中
路由总开关：开启
Claude：开启
服务地址：http://127.0.0.1:15721
```

端口一定要对上。我一开始填成了别的端口（比如 `10809`），直接连不通，后面统一以 ccswitch 页面显示的 `http://127.0.0.1:15721` 为准。

## 2. 配置 Claude Desktop 的 Gateway

在 Claude Desktop 里开启开发者模式并进入第三方推理设置：

```text
Help → Troubleshooting → Enable Developer mode
→ Developer → Configure third-party inference
```

Connection 选 `Gateway`，填下面三项：

```text
Gateway base URL = http://127.0.0.1:15721
Gateway API key = PROXY_MANAGED
Gateway auth scheme = bearer
```

这里 **不要填真实的第三方 API Key**，填 `PROXY_MANAGED` 就行，真实 Key 统一交给 ccswitch 的 Provider 管。

## 3. 导出 `.reg` 手动补 `inferenceModels`（解决 `/v1/models` 404）

只配完 Gateway 往往还不行。Claude Desktop 会去拉 `http://127.0.0.1:15721/v1/models` 获取模型列表，但 ccswitch 本地路由没实现这个接口，于是会报 `Gateway returned HTTP 404`。这个 404 只是模型列表探测失败，不代表对话链路不通。

绕过办法是在 Windows 注册表里手动把模型列表写进去：

1. 在上面填好 Gateway 表单后，点右下角 **Export** 导出 `.reg` 文件。
2. 用记事本打开，找到 `[HKEY_CURRENT_USER\SOFTWARE\Policies\Claude]`，在下面补一行：
   ```reg
   "inferenceModels"="[\"haiku\",\"sonnet\",\"opus\"]"
   ```
   只想先测单个模型的话，也可以先写 `"inferenceModels"="[\"sonnet\"]"`。
3. 保存后双击导入，或者在 PowerShell 里跑：
   ```powershell
   reg import "C:\path\to\your.reg"
   ```
4. 从系统托盘**彻底退出** Claude Desktop（不要只关窗口），再重新打开。

重启后别只盯着设置页的 Check again，直接新开一个会话发消息测试，能正常回复就说明通了。

## 几个容易踩的细节

### `haiku / sonnet / opus` 只是槽位别名

注册表里写的 `haiku`、`sonnet`、`opus` 只是给 Claude Desktop 认的槽位，真正打到上游的哪个模型全看 ccswitch 里的映射。比如你可以全指到同一个模型：

```text
主模型：deepseek-v4-flash
Haiku 默认模型：deepseek-v4-flash
Sonnet 默认模型：deepseek-v4-flash
Opus 默认模型：deepseek-v4-flash
```

也别拿“你是什么模型？”去测，模型自报家门很容易被系统提示词带偏，直接看 ccswitch 日志或上游控制台用量最准。

### 模型名里的 `[1m]` 后缀和 `HTTP 400`

有些 Provider 会用 `deepseek-v4-pro[1m]` 这类后缀标示 1M 上下文规格。如果上游面板本身要求带后缀，就原样保留；如果报了 `HTTP 400` 或 `model not found`，先把后缀去掉用基础名（如 `deepseek-v4-pro`、`deepseek-v4-flash`）测通，分清它到底是服务商认的规格名还是界面展示标签。

遇到 `Gateway returned HTTP 400` 一般说明请求已经发出去了、被上游拒了，优先核对 ccswitch 当前选中的 Provider、模型名、真实 API Key，或者直接新开一个会话试试（旧会话上下文偶尔会不兼容）。

### `thinking: false` 不用一上来就加

有的教程会建议往 ccswitch 配置里塞：

```json
{
  "thinking": false,
  "includeCoAuthoredBy": false
}
```

我实测不加也能正常跑。能用就先不管它，真碰到 `thinking`、`tool_use` 或旧上下文触发 400 时再补。

## 确认请求真的走了 ccswitch

想核实 Claude Desktop 确实走的是本地路由，直接翻 ccswitch 的日志或 SQLite 库就行：

- 日志：`C:\Users\user\.cc-switch\logs\cc-switch.log`
- 数据库：`C:\Users\user\.cc-switch\cc-switch.db`

看到请求记录里有下面这些字段并且 `status_code = 200`，链路就算彻底稳了：

```text
data_source = proxy
provider_id = 当前选中的 Provider
request_model = sonnet / haiku / opus
model = 实际上游模型
status_code = 200
```

再次感谢 LINUX DO 的 sandleft 佬分享的原方案。

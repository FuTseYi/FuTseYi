---
title: Orca 接入 DeepSeek Harness：通过 ACP 复用账号认证
date: 2026-12-12
tags: Orca, DeepSeek, ACP, Troubleshooting
---

本机已登录 DeepSeek Harness Desktop，想通过 ACP 接入 Orca 并直接复用已有账号认证，不额外配 API Key。过程中先后解决了 Node.js 版本不兼容和 ACP 默认路由指向 API Key 的问题。

## 1. 升级 Node.js 到 24

Orca 的 Chat 模式通过 `dsh --profile acp` 启动，只需安装 DeepSeek Harness CLI（不依赖 `dsh-tui`）：

```powershell
npm install -g @deepseek-ai/dsh@latest
```

安装时报版本不兼容：

```text
npm warn EBADENGINE Unsupported engine {
  package: '@deepseek-ai/dsh@0.2.2-rc.5',
  required: { node: '>=24.9.0' },
  current: { node: 'v22.19.0', npm: '11.7.0' }
}
```

本机未装 nvm / fnm，Node.js 原路径在 `D:\Dev\nodejs`。直接用 `winget` 原路径升级到 24，保留原有的 npm 目录和全局包：

```powershell
winget install --id OpenJS.NodeJS.24 --exact --source winget --location "D:\Dev\nodejs" --interactive
```

升级后 `node -v` 为 `v24.22.3`，`dsh --version` 正常。

## 2. 定位 Orca 认证失败原因

手动执行 `dsh --profile acp` 无报错，但在 Orca 中新建 DeepSeek Harness 会话直接 `Failed`，提示未登录或缺少认证。

分别测了 `web` 和 `headless` 模式：

```powershell
dsh web
```

日志显示能通过 `deepseek-account` 正常拉取模型列表：

```text
[llm-deepseek-account] model listing from https://api.deepseek.com/models loaded 2 model(s), skipped 0 row(s)
```

再用 `headless` 发起一次实际推理：

```powershell
dsh headless "你好"
```

返回缺失凭证错误：

```text
dsh: MISSING_CREDENTIAL: llm-deepseek: no API key for provider route "deepseek-official"; store DEEPSEEK_API_KEY through the credentials service (the web Models page writes it), or export DEEPSEEK_API_KEY in the launching environment
```

原因是 Provider 路由不一致：`deepseek-account` 走账号认证，`deepseek-official` 走开放平台 API Key。导出各 profile 的实际配置确认：

```powershell
foreach ($profile in @("web", "headless", "acp")) {
    Write-Host "`n=== $profile ===" -ForegroundColor Cyan
    dsh --profile $profile --dump-config |
        Select-String -Pattern "provider:|model:|agent-default-model"
}
```

`acp` 中有两处默认指向 `deepseek-official`：

```yaml
# agent-default-model
provider: deepseek-official
model: deepseek-flash

# acp
provider: deepseek-official
model: deepseek-v4-flash
```

这个问题在 Orca 仓库已有对应反馈（[stablyai/orca#62094](https://github.com/stablyai/orca/issues/62094)）：DSH Desktop 登录后只会把 `deepseek-account` 写进 `profiles/desktop/cordis.patch.yml`，而 `acp` profile 仍默认指向 `deepseek-official`。

## 3. 覆盖 `acp` Profile 配置

DSH 在 `~/.dsh/profiles/<profile>/cordis.patch.yml` 支持按 profile 单独覆盖配置。确认 `$env:USERPROFILE\.dsh\profiles\acp\cordis.patch.yml` 初始为空数组 `[]` 后，将两处 `provider` 改为 `deepseek-account`：

```powershell
$p = "$env:USERPROFILE\.dsh\profiles\acp\cordis.patch.yml"

@'
- id: agent-default-model
  name: "@deepseek-ai/dsh-agent-default-model"
  config:
    provider: deepseek-account
    model: deepseek-flash

- id: acp
  name: "@deepseek-ai/dsh-acp"
  config:
    provider: deepseek-account
    model: deepseek-flash
'@ | Set-Content -Path $p -Encoding utf8
```

## 4. 验证

再次查看 `acp` 实际生效配置：

```powershell
dsh --profile acp --dump-config |
    Select-String -Pattern "provider:|model:|agent-default-model"
```

输出已切换为 `deepseek-account`：

```yaml
# agent-default-model
provider: deepseek-account
model: deepseek-flash

# acp
provider: deepseek-account
model: deepseek-flash
```

彻底退出并重启 Orca，新建 DeepSeek Harness Chat 会话，即可复用已有账号正常对话。

参考：

- [stablyai/orca#62094 — DeepSeek Harness Chat says "not signed in" after signing in with a DeepSeek account in DSH Desktop](https://github.com/stablyai/orca/issues/62094)
- [stablyai/orca#62095 — fix(dsh): start unpicked chats on the DSH Desktop signed-in model](https://github.com/stablyai/orca/pull/62095)

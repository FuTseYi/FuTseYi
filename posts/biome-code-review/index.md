---
title: 使用 Biome 进行代码检查
date: 2025-06-07
tags: Biome, Code Quality, Tooling
---

折腾 Astro 博客项目时跑了一遍 Biome，结果扫出一堆 `.astro` 和 `.svelte` 文件的缩进和换行不一致。顺手把平时处理格式检查、自动修复和常用配置记在这里，方便后面直接翻。

## 自动修复格式

先把能自动修的格式问题直接改掉：

```bash
biome format ./src --write
```

如果本地不想全局装 Biome，直接用 `npx` 跑也行：

```bash
npx @biomejs/biome format --write ./src
```

## 查看具体差异

跑完自动格式化之后如果还有警告或报错，用 `check` 看具体哪一行不符合规则：

```bash
biome check ./src
```

输出会直接标出差异，`-` 是当前写法，`+` 是 Biome 期望的格式：

```bash
× Formatter would have printed the following content:
  1 │ - import·{·Icon·}·from·"astro-icon/components";
  2 │ + import·{·Icon·}·from·"astro-icon/components";
```

## 调整 `biome.json` 规则与忽略文件

默认规则不顺手的话，在项目根目录的 `biome.json` 里按需改缩进、行宽或关闭个别检查项：

```json
{
  "formatter": {
    "indentStyle": "space",  // 或 "tab"
    "indentWidth": 2,       // 缩进宽度
    "lineWidth": 80         // 每行最大字符数
  },
  "linter": {
    "rules": {
      "recommended": true,
      "correctness": {
        "noUnusedVariables": "off"
      }
    }
  }
}
```

不想让 Biome 动的文件直接放进 `files.ignore`：

```json
{
  "files": {
    "ignore": [
      "src/components/LightDarkSwitch.svelte",
      "src/utils/url-utils.ts"
    ]
  }
}
```

改完配置再跑一遍 `biome check ./src` 确认通过即可。

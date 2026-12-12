---
title: Astro 博客的 Waline 评论系统集成与定制
date: 2025-10-11
tags: Astro, Waline, TypeScript
---

之前用 Astro 搭博客的时候，想给静态页面加一套评论和阅读量统计。对比了一圈 Disqus、Giscus、Utterances 之后，最后选了 Waline：开源无广告、数据能放自己这边、自带浏览量和评论数统计，支持 Markdown、数学公式、表情包和图片上传，国内访问也比较稳。

一开始直接把配置硬编码在组件里跑通了，后来随着样式定制和页面场景变多，顺手做了一轮重构：把配置抽到 `src/config.ts` 集中管理，补上 TypeScript 类型和 Props 覆盖，再解决了几个实际碰到的前端小坑。下面把整套实现记下来。

桌面端效果：

![2025-10-26_12-27-09.png](assets/20251026122713327.png)

移动端效果：

![2025-10-26_12-28-32.png](assets/20251026122903497.png)

## 目录结构

整套集成基于 Astro 4、Tailwind CSS、TypeScript 和 Waline Client v3，后端部署在自己的服务地址上。整理完之后的几个核心文件：

```text
src/
├── types/config.ts               # WalineConfig 类型定义
├── config.ts                     # walineConfig 全局配置
├── components/Waline.astro       # 评论组件与样式
├── layouts/Layout.astro          # 引入 Waline 样式表
└── pages/
    ├── posts/[...slug].astro     # 文章页统计与评论区
    └── about.astro               # 关于页独立评论区
```

## 把配置从组件里抽出来

最早的写法是把 `SERVER_URL`、语言、表情包、`placeholder` 全硬编码在 `Waline.astro` 和内联 `<script>` 里，改一项配置得翻好几个地方，不同页面想开关某个功能也不好覆盖。

重构后先在 `src/types/config.ts` 定义类型：

```typescript
// src/types/config.ts
export type WalineConfig = {
  serverURL: string;
  lang?: "en" | "zh" | "zh-CN" | "zh-TW" | "jp" | "jp-JP";
  pageview?: boolean;
  comment?: boolean;
  emoji?: string[];
  meta?: ("nick" | "mail" | "link")[];
  requiredMeta?: ("nick" | "mail" | "link")[];
  wordLimit?: number | [number, number];
  pageSize?: number;
  login?: "enable" | "disable" | "force";
  reaction?: boolean | string[];
  locale?: {
    placeholder?: string;
    sofa?: string;
    [key: string]: string | undefined;
  };
  placeholderConfig?: {
    nick?: string;
    mail?: string;
    link?: string;
  };
};
```

然后把所有全局选项集中放到 `src/config.ts`：

```typescript
// src/config.ts
import type { WalineConfig } from "./types/config";

export const walineConfig: WalineConfig = {
  serverURL: "https://waline.xieyi.org/",
  lang: "en", // 留空则自动按 siteConfig.lang 映射
  pageview: true,
  comment: true,
  emoji: [
    "https://unpkg.com/@waline/emojis@1.2.0/weibo",
    "https://unpkg.com/@waline/emojis@1.2.0/alus",
    "https://unpkg.com/@waline/emojis@1.2.0/bilibili",
  ],
  meta: ["nick", "mail", "link"],
  requiredMeta: ["nick", "mail"],
  wordLimit: 0,
  pageSize: 5,
  login: "enable",
  reaction: [
    "https://api.iconify.design/material-symbols-light:heart-check-outline-rounded.svg",
  ],
  locale: {
    placeholder: "Leave your thoughts here... 💭",
    sofa: "Be the first to share your thoughts!",
  },
  placeholderConfig: {
    nick: "Your Name ✨",
    mail: "Your Email 📧",
    link: "Your Website 🌐",
  },
};
```

## 组件封装与 Props 覆盖

`src/components/Waline.astro` 负责读取全局配置、允许页面通过 Props 局部覆盖、按站点语言自动映射 Waline 语言，然后把配置序列化挂到 DOM 的 `data-config` 上传给客户端脚本：

```astro
<!-- src/components/Waline.astro -->
---
import { siteConfig, walineConfig } from "@/config";
import type { WalineConfig } from "@/types/config";

interface Props extends Partial<WalineConfig> {
  path?: string;
}

const { path, ...propsConfig } = Astro.props;

const mergedConfig: WalineConfig = {
  ...walineConfig,
  ...propsConfig,
};

const langMap: Record<string, string> = {
  en: "en",
  zh_CN: "zh-CN",
  zh_TW: "zh-TW",
  ja: "jp",
  ko: "en", // Waline 不支持韩语，回退到英语
};

const WALINE_LANG = mergedConfig.lang || langMap[siteConfig.lang] || "en";

const walineClientConfig = JSON.stringify({
  lang: WALINE_LANG,
  serverURL: mergedConfig.serverURL,
  pageview: mergedConfig.pageview,
  comment: mergedConfig.comment,
  emoji: mergedConfig.emoji,
  meta: mergedConfig.meta,
  requiredMeta: mergedConfig.requiredMeta,
  wordLimit: mergedConfig.wordLimit,
  pageSize: mergedConfig.pageSize,
  login: mergedConfig.login,
  reaction: mergedConfig.reaction,
  locale: mergedConfig.locale,
  placeholderConfig: mergedConfig.placeholderConfig,
});
---

<div
  id="waline"
  class="rounded-[var(--radius-large)]"
  data-config={walineClientConfig}
  data-path={path || Astro.url.pathname}
></div>
```

这样在页面里调用就很简单，全局默认直接写 `<Waline />`，个别页面想改路径或关掉反应按钮时直接传 Props 覆盖：

```astro
<Waline />
<Waline path="/about" reaction={false} />
<Waline comment={entry.data.disableComments ? false : true} />
```

## 客户端初始化与 Astro 页面切换

客户端脚本从 `#waline` 的 `data-config` 读出配置并调用 `@waline/client` 的 `init`。因为博客开了 Astro ViewTransitions，除了首次加载，还需要在 `astro:after-swap` 事件里重新初始化：

```typescript
import { init } from "https://unpkg.com/@waline/client@v3/dist/waline.js";

function initWaline() {
  const currentPath = window.location.pathname;
  const walineEl = document.querySelector("#waline") as HTMLElement | null;
  if (!walineEl) {
    console.warn("[Waline] Container element not found");
    return;
  }

  const configStr = walineEl.dataset.config;
  if (!configStr) {
    console.error("[Waline] Configuration not found");
    return;
  }

  let config;
  try {
    config = JSON.parse(configStr);
  } catch (error) {
    console.error("[Waline] Failed to parse configuration:", error);
    return;
  }

  return init({
    el: "#waline",
    serverURL: config.serverURL,
    path: walineEl.dataset.path || currentPath,
    lang: config.lang,
    pageview: config.pageview,
    comment: config.comment,
    emoji: config.emoji,
    meta: config.meta,
    requiredMeta: config.requiredMeta,
    wordLimit: config.wordLimit,
    pageSize: config.pageSize,
    login: config.login,
    reaction: config.reaction,
    locale: config.locale,
  });
}

let walineInstance: ReturnType<typeof initWaline>;

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", () => {
    walineInstance = initWaline();
  });
} else {
  walineInstance = initWaline();
}

document.addEventListener("astro:after-swap", () => {
  walineInstance = initWaline();
});
```

另外要在 `src/layouts/Layout.astro` 的 `<head>` 里引入 Waline 的基础样式：

```astro
<link rel="stylesheet" href="https://unpkg.com/@waline/client@v3/dist/waline.css" />
```

## 踩过的几个坑和改法

### 1. 登录或退出后自定义 placeholder 被重置

Waline 头部输入框（昵称、邮箱、网站）的自定义 placeholder 在用户登录或退出登录时会因为 DOM 重绘被刷回默认文案。最后直接用 `MutationObserver` 监听 `#waline` 容器变化，DOM 一重绘就重新写一遍：

```typescript
const applyPlaceholders = () => {
  if (!config.placeholderConfig) return;

  const inputs = {
    nick: document.querySelector('#waline .wl-header input[name="nick"]') as HTMLInputElement | null,
    mail: document.querySelector('#waline .wl-header input[name="mail"]') as HTMLInputElement | null,
    link: document.querySelector('#waline .wl-header input[name="link"]') as HTMLInputElement | null,
  };

  if (inputs.nick && config.placeholderConfig.nick) {
    inputs.nick.placeholder = config.placeholderConfig.nick;
  }
  if (inputs.mail && config.placeholderConfig.mail) {
    inputs.mail.placeholder = config.placeholderConfig.mail;
  }
  if (inputs.link && config.placeholderConfig.link) {
    inputs.link.placeholder = config.placeholderConfig.link;
  }
};

setTimeout(applyPlaceholders, 100);

const observer = new MutationObserver(applyPlaceholders);
const walineContainer = document.querySelector("#waline") as HTMLElement | null;
if (walineContainer) {
  observer.observe(walineContainer, { childList: true, subtree: true });
}
```

### 2. 表情包和 GIF 弹出层在移动端跑偏、桌面端关不回去

这是调样式时折腾最久的一个问题。原本表情包弹窗用的是 `position: absolute`，在手机上直接飘到屏幕外面，微博/阿鲁斯/B 站几个选项卡完全点不到；但改成 `position: relative` 之后，桌面端又冒出新毛病——点关闭后弹窗收不回去，评论框一直被撑着，刷新页面才能恢复。

开 DevTools 扒了一下 DOM 才搞明白原因：Waline 控制弹窗显隐靠的是增删 `.display` 类名，隐藏时并没有设 `display: none`，只是去掉 `.display` 并清空里面的图片，容器和按钮还留在文档流里。一旦改成 `position: relative`，哪怕内容清空了也照样占位。

知道机制后改法就很干脆，直接按 `.display` 状态写 10 行 CSS，桌面端和移动端一起解决：

```css
/* 隐藏未激活的弹出层 */
#waline .wl-emoji-popup:not(.display),
#waline .wl-gif-popup:not(.display) {
  display: none !important;
}

/* 激活时用相对定位自然撑开容器 */
#waline .wl-emoji-popup.display,
#waline .wl-gif-popup.display {
  position: relative !important;
  left: 0 !important;
  right: 0 !important;
  transform: none !important;
  margin-top: 0.5rem;
}
```

### 3. 移动端文章统计栏太挤

文章顶部同时放了字数、阅读时间、Waline 浏览量和评论数，手机竖屏下排成一行很挤。用 Tailwind 的 `flex-wrap`、`gap-3 md:gap-5`，再给 `views` 和 `comments` 文字套上 `hidden sm:inline`，小屏只留图标和数字，640px 以上再把文字展开：

```astro
<!-- src/pages/posts/[...slug].astro -->
<div class="flex flex-row flex-wrap text-black/30 dark:text-white/30 gap-3 md:gap-5 mb-3 transition onload-animation">
  <!-- 字数统计 -->
  <div class="flex flex-row items-center">
    <div class="transition h-6 w-6 rounded-md bg-black/5 dark:bg-white/10 text-black/50 dark:text-white/50 flex items-center justify-center mr-2">
      <Icon name="material-symbols:notes-rounded"></Icon>
    </div>
    <div class="text-sm">{remarkPluginFrontmatter.words} {" " + i18n(I18nKey.wordsCount)}</div>
  </div>

  <!-- 阅读时间 -->
  <div class="flex flex-row items-center">
    <div class="transition h-6 w-6 rounded-md bg-black/5 dark:bg-white/10 text-black/50 dark:text-white/50 flex items-center justify-center mr-2">
      <Icon name="material-symbols:schedule-outline-rounded"></Icon>
    </div>
    <div class="text-sm">
      {remarkPluginFrontmatter.minutes} {" " + i18n(remarkPluginFrontmatter.minutes === 1 ? I18nKey.minuteCount : I18nKey.minutesCount)}
    </div>
  </div>

  <!-- Waline 浏览量统计 -->
  <div class="flex flex-row items-center">
    <div class="transition h-6 w-6 rounded-md bg-black/5 dark:bg-white/10 text-black/50 dark:text-white/50 flex items-center justify-center mr-2">
      <Icon name="material-symbols:visibility-outline-rounded"></Icon>
    </div>
    <div class="text-sm">
      <span class="waline-pageview-count" data-path={Astro.url.pathname}>0</span>
      <span class="waline-text-views hidden sm:inline">views</span>
    </div>
  </div>

  <!-- Waline 评论数统计 -->
  <div class="flex flex-row items-center">
    <div class="transition h-6 w-6 rounded-md bg-black/5 dark:bg-white/10 text-black/50 dark:text-white/50 flex items-center justify-center mr-2">
      <Icon name="material-symbols:comment-outline-rounded"></Icon>
    </div>
    <div class="text-sm">
      <span class="waline-comment-count" data-path={Astro.url.pathname}>0</span>
      <span class="waline-text-comments hidden sm:inline">comments</span>
    </div>
  </div>
</div>

<Waline />
```

## 样式与暗色模式定制

Waline 暴露了不少 CSS 变量，我直接接上了博客原本的 `--primary`、`--page-bg` 和基于 `--hue` 的 OKLCH 配色，背景设为透明，暗色模式跟着 `:root.dark` 自动切：

```css
#waline {
  --waline-theme-color: var(--primary);
  --waline-active-color: var(--primary);
  --waline-bgcolor: transparent;
  --waline-bgcolor-light: var(--page-bg);
  --waline-text-color: oklch(0.40 0.02 var(--hue));
  --waline-grey-color: oklch(0.60 0.02 var(--hue));
  --waline-border-color: oklch(0.90 0.01 var(--hue));
  --waline-border: 1px solid oklch(0.90 0.01 var(--hue));
  --waline-avatar-size: 3rem;
  --waline-border-radius: 0.75rem;
}

:root.dark #waline {
  --waline-text-color: oklch(0.85 0.02 var(--hue));
  --waline-grey-color: oklch(0.65 0.02 var(--hue));
  --waline-border-color: oklch(0.30 0.02 var(--hue));
  --waline-border: 1px solid oklch(0.30 0.02 var(--hue));
}
```

文章底部的 Reaction 按钮也顺手换成了空心/实心两套爱心图标，点亮时加了一段轻量的弹跳动画：

```css
#waline .wl-reaction-item img {
  content: url('https://api.iconify.design/material-symbols-light:heart-check-outline-rounded.svg');
  filter: invert(25%);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

#waline .wl-reaction-item.active img {
  content: url('https://api.iconify.design/material-symbols-light:heart-check-rounded.svg');
  animation: reaction-bounce 0.6s cubic-bezier(0.68, -0.55, 0.265, 1.55);
}

@keyframes reaction-bounce {
  0% { transform: scale(1); }
  25% { transform: scale(1.3) rotate(-10deg); }
  50% { transform: scale(1.1) rotate(10deg); }
  75% { transform: scale(1.2) rotate(-5deg); }
  100% { transform: scale(1); }
}
```

## 参考资源

- [Waline 官方文档](https://waline.js.org/)
- [Astro 官方文档](https://docs.astro.build/)
- [MDN - MutationObserver](https://developer.mozilla.org/en-US/docs/Web/API/MutationObserver)
- [OKLCH 色彩空间](https://oklch.com/)
- [Tailwind CSS 响应式设计](https://tailwindcss.com/docs/responsive-design)
- [TypeScript 类型系统](https://www.typescriptlang.org/docs/handbook/2/types-from-types.html)

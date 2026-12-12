---
title: GitHub README 透明图片出现灰底的解决方法
date: 2026-11-02
tags: GitHub, README, SVG, Troubleshooting
---

整理 README 里的组织 Logo 时碰到一个很怪的现象：图片本身是透明背景的，在网站和本地编辑器预览里都完全正常，唯独传到 GitHub 页面上多了一层灰底。

一开始我以为是图片代理缓存或者文件导出有问题，对比了一圈原图和网页渲染结果，发现文件本身没毛病，问题出在 README 最终生成的 `<img>` 标签上。

我的 README 是脚本从网站内容自动生成的，里面给每个 Logo 同时写了宽高：

```html
<img src="logo.svg" alt="" width="32" height="32" align="middle">
```

去查了一下，[GitHub Community 里正好有人反馈过同样的问题](https://github.com/orgs/community/discussions/192847)：GitHub 渲染 Markdown 里的 `<img>` 时，如果同时声明了 `width` 和 `height`，透明图就会被垫上一层灰色背景，删掉其中一个属性就能绕过去。

所以我只改了生成脚本，保留 `width`，把 `height` 去掉：

```diff
- <img src="logo.svg" alt="" width="32" height="32" align="middle">
+ <img src="logo.svg" alt="" width="32" align="middle">
```

高度直接按图片原本的宽高比自适应，SVG 文件、图片链接和网站本身的 CSS 都不用动。重新跑一遍同步脚本更新网站仓库和个人主页的 README 后，灰底就消失了。

参考：[GitHub Community — GitHub adds grey background color to img in markdown](https://github.com/orgs/community/discussions/192847)

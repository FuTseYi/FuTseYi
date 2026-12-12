---
title: 使用 Cloudflare 与 PicList 搭建图床
date: 2025-05-12
tags: Cloudflare, PicList, Image Hosting
---

记一下自己用 Cloudflare R2 配 PicList 搭图床的完整步骤和踩过的几个小坑。

## 准备工作

1. 一个 Cloudflare 账号，开通 R2（需要绑一下支付方式，但可以选 0 元免费计划，包含 10 GB 存储和每月 1000 万次读取）。
2. 一个绑定在 Cloudflare 的域名（便宜的就行，用来给图片做自定义访问域）。
3. 安装 [PicList](https://github.com/Kuingsmile/PicList)（也可从 [PicList 官网](https://piclist.cn/) 下载）。

## 1. 创建 Cloudflare R2 存储桶

登录 [Cloudflare 仪表盘](https://dash.cloudflare.com/)，进入 **R2**，起个名字建一个存储桶：

![202408281607397](assets/202408281607397.png)

建完之后给存储桶配一下公网访问域。Cloudflare 自带的 `r2.dev` 子域有功能和速率限制，建议直接挂自己的自定义域名。

## 2. 创建 S3 API 令牌

回到 R2 页面，进 **管理 R2 API 令牌**，新建一个令牌并选好读写权限：

![PixPin_2025-05-29_21-41-06](assets/pixpin-2025-05-29-21-41-06.png)

创建完成后页面会给出三项接入信息：**访问秘钥 ID（AccessKeyId）**、**机密访问秘钥（SecretAccessKey）** 以及 **终结点（endpoint）**。这几个值关掉页面就看不到了，记得当场复制保存好。

![202408281710556](assets/202408281710556.png)

## 3. 在 PicList 里配置 S3 图床

PicList 内置列表里没有直接标 Cloudflare R2，去左侧 **插件设置** 搜 `s3` 安装即可。

踩过一个小坑：之前看到有 `s3` 和 `s3-lls` 两个插件，一度以为只有 `s3-lls` 能拼出 `自定义域名/文件路径/文件名` 的正确链接，后来发现其实关键在于**关闭这两个选项**：

- 不要勾选 **ForcePathStyle**
- 不要勾选 **Bucket 前缀**

![PixPin_2025-06-18_18-45-45.png](assets/20250618184603075.png)

各项参数照着填就行：

- **图床配置名**：随便起
- **应用秘钥 ID**：填上一步的 `AccessKeyId`
- **应用秘钥**：填 `SecretAccessKey`
- **桶名**：R2 存储桶名
- **文件路径**：我用的是 `content/{year}/{month}/{fileName}.{extName}`，按年月分目录方便后期翻找
- **地区**：填 `AUTO`，或者 `APAC`（亚太）
- **自定义节点**：填 R2 给的 `endpoint`
- **自定义域名**：填绑好的自定义域（或 `r2.dev` 公开地址）

关于**文件路径**的占位符规则，可以参考下面这张表自由组合：

![202408281844639](assets/202408281844639.png)

举两个例子：

- 写成 `{year}/{month}/{fileName}.{extName}`，2024 年 8 月上传 `xxx.jpg` 会存到 `桶名/2024/08/xxx.jpg`。
- 写成 `{year}/{month}/{fileName}/{md5}.{extName}`，则会存到 `桶名/2024/08/xxx/` 下，并以文件 MD5 重命名。

## 4. 开启 PicList 云端管理

如果想直接在 PicList 里预览图片、批量复制链接、建文件夹或删旧图，可以进左侧的 **管理** 页面，选 **S3 兼容云**，把上面的桶名、密钥和节点信息再填一遍：

![PixPin_2025-05-29_22-32-59](assets/pixpin-2025-05-29-22-32-59.png)

配完就能直接在客户端里管云端文件，不用每次切回 Cloudflare 面板。

## 5. 用 GitHub 仓库备份配置

换电脑时重新填一遍挺麻烦的，我直接在 PicList 里开了云同步，把配置文件备份到自己的 GitHub 私有仓库（`Piclist_Backup`）：

![PixPin_2025-05-30_13-26-30](assets/pixpin-2025-05-30-13-26-30.png)

## 参考链接

- <https://www.zbf1009.top/archives/28>
- <https://tyxiaoming.xin/2025/01/12/%E6%90%AD%E5%BB%BA%E5%9B%BE%E5%BA%8A/>

<p align="center">
<strong><code>~/blog</code></strong><br>
<em>一个终端风格的个人博客系统</em>
</p>

> ⚠️ 这是一个**独立博客系统**，从头到尾纯手写，**不是 WordPress 插件，也不是 WordPress 主题**。不依赖任何 CMS 或框架。

---

# ~/blog

一个极简终端风格的个人博客系统。纯手写，无框架，无构建工具。突出内容本身，回归阅读本质。

## 特性

- **终端风格 UI** — 像素风标题、等宽字体、命令式交互
- **文章分类即目录** — 用 `path` 字段模拟文件系统，通过 `cd/ls` 命令浏览分类
- **实时同步** — 管理后台增删改文章后，所有已打开首页通过 SSE 即时更新
- **后台管理** — 密码保护的仪表盘 + 文件管理器 + 分类设置
- **一言 (Hitokoto)** — 可配置刷新间隔，打字机效果，SVG 倒计时环
- **二维码生成** — 服务端 `python3-qrcode` 渲染，无外部 API
- **本地字体** — 全站资源自托管，无外部 CDN 依赖

## 文章管理（创新设计）

传统博客用标签或分类目录树管理文章。本项目引入一种全新的交互方式：

### 分类即路径

每篇文章有一个 `path` 字段（如 `"/"`、`"/tech/"`、`"/life/随笔/"`），相当于给它分配一个"目录"。**目录不需要提前创建**——新建文章时填入路径，该路径即自动"存在"。删除目录下最后一篇文章，路径自然消失。

### 终端式导航

首页下方的伪终端支持完整目录操作：

```
$ cd /tech/           切换到 /tech/ 分类
$ ls                  列出当前分类下的所有文章
$ cd ..               返回上级分类
$ pwd                 显示当前路径
$ cd /                回到根目录
$ clear               清屏
```

路径栏位于文章列表上方，显示为面包屑 `~ / tech`，点击任意段即可跳转。也可以点击路径栏空白处或 `cd` 按钮直接输入路径。

### 跨目录搜索

点击路径栏右侧的 `?` 按钮进入搜索模式，输入关键词即可跨所有目录搜索文章标题、内容和标签。搜索结果会标注每篇文章所在的路径。

### 管理后台中的分类

后台「文件管理」页面同样有路径栏，在此处浏览到目标目录后，点击「+ 新建文章」会自动将该目录路径赋给新文章。**编辑文章不修改路径**，确保分类稳定。

这种设计让文章分类变成一次终端交互体验，而非表单填写。

## 技术栈

| 层 | 选型 |
|----|------|
| 后端 | Python 3 + `ThreadingHTTPServer` |
| 前端 | 纯 HTML + CSS + JavaScript |
| 存储 | JSON 文件（`data/` 目录） |
| 推送 | Server-Sent Events (`/api/events`) |
| QR 码 | `python3-qrcode` + Pillow |
| 字体 | JetBrains Mono（英文）+ GoogleSans（中文） |

## 快速开始

```bash
# 安装依赖（Debian/Ubuntu）
apt install python3 python3-pip python3-pil
pip3 install qrcode[pil]

# 启动
python3 server.py
```

服务默认监听 `0.0.0.0:3000`。

### systemd 自启

```ini
[Unit]
Description=~/blog
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/path/to/blog
ExecStart=/usr/bin/python3 /path/to/blog/server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

## 项目结构

```
~/blog/
├── server.py              # HTTP 服务器（API + 静态文件）
├── index.html             # 博客首页
├── admin/index.html       # 管理后台
├── assets/                # 静态资源（字体、背景等）
└── data/
    ├── config.json        # 博客配置
    ├── auth.json          # 密码哈希 + Token
    ├── articles/          # 已发布文章
    └── trash/             # 已删除文章（软删除）
```

## 背景设置

通过管理后台设置页面配置：

- 支持图片或视频背景
- 图片 ≥800×600，≤5MB
- 视频 ≥640×360，≤200MB
- 无背景时纯黑底色，不加载任何资源

## 许可

MIT

# novnc-desktop · 面向 AI Agent 的 VNC 桌面共享工具

Agent 可以把远程 Linux 桌面交给你。你可以通过浏览器操作这个桌面上的窗口，完成后由 Agent 在原会话继续工作。

- **网页**：打开后台管理页面、测试本地 Web 应用，或接手在线文档进行筛选。
- **桌面应用**：在文件管理器中选择文件、查看 PDF，或操作图形化开发工具。应用需要安装在远程主机，并在当前 VNC 桌面中打开。

连接者可以看到该桌面上显示的其他窗口和弹窗。需要限定共享范围时，可在专用 VNC 会话里只打开目标应用。

中文首页提供带工具栏的 noVNC 标准版和直接进入桌面的 VNC Lite。在已验证的 Debian 包中，VNC Auto 是 Lite 的兼容入口。

## 部署网页

适用于 Linux。已验证的前端基线是 Debian noVNC 1.0.0-2。准备一个完整、可写的 noVNC 静态目录副本，在本仓库根目录执行以下命令，将路径换成你的副本。

```sh
webroot=/path/to/novnc
patch --dry-run -d "$webroot" -p1 < novnc.patch &&
patch -d "$webroot" -p1 < novnc.patch &&
cp -R web/. "$webroot/"
```

让 websockify 从该目录提供网页并连接已授权的 VNC 会话。例如已有本机 VNC 服务监听 5901 时，运行：

```sh
websockify --web "$webroot" 127.0.0.1:6080 127.0.0.1:5901
```

在 VS Code Remote SSH 的“端口”面板转发 6080，打开对应本地地址的根路径。标准版默认简体中文，访问 `vnc.html?lang=en` 可使用英文。已有 Unix socket 网关的部署方式见 skill。

## 共享 Ubuntu 实际桌面

对 Agent 说“共享我已登录的 Ubuntu 桌面”。在 X11 环境中，Agent 可通过 x0tigervncserver 捕获已有会话。测试时已从浏览器进入 1920×1080 的 Ubuntu 桌面并由用户解锁。使用 VS Code 时，在“端口”面板转发 Agent 提供的服务器端口，再打开面板对应的本地地址。[会话识别、转发和排障步骤](skills/novnc-desktop/SKILL.md#共享已登录的-ubuntu-桌面)

## 安装 Agent skill

从仓库根目录执行：

```sh
mkdir -p ~/.agents/skills
cp -R skills/novnc-desktop ~/.agents/skills/
```

使用示例：“用 novnc-desktop 分享当前桌面，发我能选择 VNC Lite 的首页。”

本项目采用 MPL-2.0。前端补丁基于 [noVNC](https://github.com/novnc/noVNC)，完整客户端和 websockify 由各自项目提供。

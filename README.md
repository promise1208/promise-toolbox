# novnc-desktop · 面向 AI Agent 的 VNC 桌面共享工具

当 Agent 在远程服务器上操作浏览器，需要你登录、筛选表格或检查页面时，可以把当前桌面交给你。Agent 按随附的 skill 找到已有 VNC 会话并验证连接，你通过 SSH 端口转发在本机浏览器打开链接。操作完成后告诉 Agent，它就能在同一个会话中继续工作。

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

## 安装 Agent skill

从仓库根目录执行：

```sh
mkdir -p ~/.agents/skills
cp -R skills/novnc-desktop ~/.agents/skills/
```

使用示例：“用 novnc-desktop 分享当前桌面，发我能选择 VNC Lite 的首页。”

本项目采用 MPL-2.0。前端补丁基于 [noVNC](https://github.com/novnc/noVNC)，完整客户端和 websockify 由各自项目提供。

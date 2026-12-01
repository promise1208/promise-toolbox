---
name: novnc-desktop
description: 当用户要求共享本服务器上的已有 VNC 桌面、通过 VS Code Remote SSH 打开 noVNC 或 VNC Lite、恢复 6080 入口或维护中文选择页时使用。
---

# 共享已有的 noVNC 桌面

用户需要接手网页或图形应用时，复用目标 VNC 桌面。从该桌面打开所需网站、文件管理器、文档查看器或其他已安装的应用。从 SSH 启动窗口时，使用目标会话的 DISPLAY 和对应 X11 授权环境，确认窗口出现在该桌面后再交给用户。共享范围是整个桌面，包括可见的其他窗口和弹窗。用户操作期间暂停鼠标和键盘自动化，收到交还信号后继续。浏览器登录由用户自行完成；Cookie、密码及 X11 授权文件仅由原会话使用。

## 找到会话

运行下面的只读检查。输出是当前用户拥有、同时提供网页和 VNC 套接字的会话目录。目录名随会话变化。

```bash
for session_dir in "${XDG_RUNTIME_DIR:-/tmp}"/novnc.* /tmp/qqsheet.*; do
    if test -O "$session_dir" && test -S "$session_dir/web.sock" && test -S "$session_dir/view.sock"; then
        printf '%s\n' "$session_dir"
    fi
done
```

将选中的路径赋给 shell 变量 `session_dir`。有多个候选时，核对目标桌面归属；没有候选时，报告已有会话不可用。用 `curl -fsS --max-time 3 --unix-socket "$session_dir/web.sock" http://localhost/ | cmp - "$NOVNC_DESKTOP_ROOT/web/index.html"` 核对选择页。将 NOVNC_DESKTOP_ROOT 设为本仓库的绝对路径。部署步骤见仓库 README；若网关以其他路径提供服务，使用实际会话所有者指定的 socket。

## 打开入口

先用 `ss -ltnp 'sport = :6080'` 检查监听。已有转发时核对监听者的目标套接字并复用。端口被其他服务使用时另选空闲端口。用户请求共享且端口空闲时，可在服务器上执行：

```bash
port=6080
setsid -f timeout 1h socat "TCP4-LISTEN:$port,bind=127.0.0.1,reuseaddr,fork" \
    "UNIX-CONNECT:$session_dir/web.sock" </dev/null >/dev/null 2>&1
```

转发目标是提供 HTTP 和 WebSocket 的 `web.sock`。`view.sock` 使用原始 VNC 协议。服务只绑定回环，用户通过自己的 SSH 连接访问。在本机多人共用且本地账号间需要隔离时，保留私有 Unix socket，改用 OpenSSH 的 `-L 127.0.0.1:6080:/远端会话目录/web.sock` 直接转发。

## 验证与交付

在服务器检查首页和客户端，再验证 WebSocket。握手成功会返回 101，探测在两秒后主动结束。

```bash
for page in / /vnc.html /vnc_lite.html /vnc_auto.html; do
    curl -fsS --max-time 3 -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:$port$page"
done
curl -s --http1.1 --max-time 2 -o /dev/null -w '%{http_code}\n' \
    -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
    -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Protocol: binary' \
    -H "Sec-WebSocket-Key: $(openssl rand -base64 16)" \
    "http://127.0.0.1:$port/websockify"
```

请用户在 VS Code Remote SSH 的“端口”面板转发服务器端口，再打开本地首页 `http://127.0.0.1:<本地端口>/`。标准版带工具栏、剪贴板和缩放；VNC Lite 直接进入桌面；VNC Auto 是指向 Lite 的兼容入口。告知本次转发的实际时限。故障排查按 Unix socket、服务器回环端口、SSH 本地端口依次检查。

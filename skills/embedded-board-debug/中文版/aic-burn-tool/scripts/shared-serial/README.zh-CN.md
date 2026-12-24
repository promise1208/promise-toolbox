# Windows 共享串口

开发板的 COM 口由一个后台服务打开。Codex 用命令行收发，操作员可以在 PowerShell 或 MobaXterm 中同时查看输出、输入命令。两个窗口会跟随服务切换串口。

## 首次安装

在本说明所在目录打开 PowerShell，准备 Python 3.11 或更新版本。已安装过的电脑可直接进入下一节。新电脑执行以下命令。

```powershell
$serialDir = Join-Path $env:USERPROFILE 'src\serial-share'
$binDir = Join-Path $env:USERPROFILE 'bin'
$serialTool = Join-Path $binDir 'serial-share.cmd'
if ((Test-Path $serialDir) -or (Test-Path $serialTool)) { throw '检测到已有安装，请先核对目录。' }
New-Item -ItemType Directory -Force -Path $binDir, (Split-Path $serialDir) | Out-Null
Copy-Item -LiteralPath .\src\serial-share -Destination $serialDir -Recurse
py -3 -m venv "$serialDir\.venv"
if ($LASTEXITCODE) { throw '创建虚拟环境失败。' }
& "$serialDir\.venv\Scripts\python.exe" -m pip install pyserial==3.5
if ($LASTEXITCODE) { throw '安装 pySerial 失败。' }
Copy-Item -LiteralPath .\bin\serial-share.cmd -Destination $serialTool
& $serialTool list
```

## 连接和查看

先用 `status` 查看当前会话。下面的 COM3 和波特率要换成目标板的实际值。

```powershell
$serialTool = Join-Path $env:USERPROFILE 'bin\serial-share.cmd'
& $serialTool status
& $serialTool list
& $serialTool open COM3 --baud 115200
& $serialTool read --bytes 4096
```

双击 `terminal/SerialTerminal.exe` 打开交互终端，保留其旁边的 `src` 目录。Enter 发送一行，Ctrl+C 向板端发送中断字符，F12 退出。用 `--read` 读取一次，或用 `--follow` 持续读取。也可以在已安装的 MobaXterm 中新建 Telnet 会话，地址填 `127.0.0.1`，端口填 `2323`，字符集选 UTF-8。命令行控制服务使用本机端口 `2324`。结束使用后执行 `& $serialTool close` 释放 COM 口。

## MobaXterm 启动器

双击 `terminal/MobaXtermLauncher.exe` 会打开桌面上名为 `Agent 串口.lnk` 的快捷方式。首次使用时，在 Windows 桌面选择“新建 → 快捷方式”，目标填写本机 MobaXterm 可执行文件的完整路径（带双引号），后面加上空格和 `-newtab "telnet 127.0.0.1 2323"`，名称填写 `Agent 串口`。先用 `serial-share.cmd status` 启动共享服务，再打开此启动器。PowerShell 版入口是同目录的 `SerialTerminal.exe`。

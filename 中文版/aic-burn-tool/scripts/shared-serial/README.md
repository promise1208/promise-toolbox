# Shared serial for Windows

One background process owns the board's COM port. The CLI and interactive viewers share that process. The supplied PowerShell viewer looks for the CLI in the current user's bin folder. The following layout supports both that viewer and MobaXterm.

## Set up

Open PowerShell in this directory. On a fresh installation, run the following with Python 3.11 or later. If either destination already exists, inspect the existing installation first. A working installation can be reused.

```powershell
$serialDir = Join-Path $env:USERPROFILE 'src\serial-share'
$binDir = Join-Path $env:USERPROFILE 'bin'
$serialTool = Join-Path $binDir 'serial-share.cmd'
if ((Test-Path $serialDir) -or (Test-Path $serialTool)) { throw 'Serial Share installation already exists.' }
New-Item -ItemType Directory -Force -Path $binDir, (Split-Path $serialDir) | Out-Null
Copy-Item -LiteralPath .\src\serial-share -Destination $serialDir -Recurse
py -3 -m venv "$serialDir\.venv"
if ($LASTEXITCODE) { throw 'Virtual environment creation failed.' }
& "$serialDir\.venv\Scripts\python.exe" -m pip install pyserial==3.5
if ($LASTEXITCODE) { throw 'pySerial installation failed.' }
Copy-Item -LiteralPath .\bin\serial-share.cmd -Destination $serialTool
& $serialTool list
```

## Connect

Use the actual port and baud rate for the board. Check the current selection before opening a different port. The service starts on demand. The default serial format is 8N1.

```powershell
$serialTool = Join-Path $env:USERPROFILE 'bin\serial-share.cmd'
& $serialTool status
& $serialTool open COM3 --baud 115200
& $serialTool read --bytes 4096
```

Open `terminal/SerialTerminal.exe` to see the same session. Enter sends a line, Ctrl+C sends an interrupt byte to the board, and F12 exits the viewer. Use `--read` for a single read or `--follow` to stream output. Keep the executable beside its `src` folder. You can also invoke the supplied `terminal/src/shared-terminal.ps1` directly.

In MobaXterm, create a **Telnet** session to `127.0.0.1` on port `2323` with UTF-8 encoding. MobaXterm is installed separately. The CLI uses the local control port `2324`. Both viewers follow port changes. When finished with the board, `& $serialTool close` releases the COM port.

## Capture evidence

Read the current cursor and generation from `status`. Use `send <command> --ending cr --generation <generation>` for firmware that expects CR. Use `read --cursor <cursor> --json` after the action. Decode the Base64 data, advance the cursor and record any truncation. The replay buffer holds the latest 65,536 bytes of the active session.

## Test the bridge

From the installed serial source directory, run `.\.venv\Scripts\python.exe -B -m unittest discover -s tests`. The tests exercise the launcher and local sockets with simulated serial devices.

## MobaXterm launcher

Double-click `terminal/MobaXtermLauncher.exe` to open the shared session in your installed MobaXterm. This launcher opens the desktop shortcut named exactly `Agent 串口.lnk`. To create it, choose **New → Shortcut** on the Windows desktop. Set the target to your installed MobaXterm executable in quotes followed by `-newtab "telnet 127.0.0.1 2323"`, then name the shortcut `Agent 串口`. Start the shared service with `serial-share.cmd status` before opening this viewer. For the PowerShell viewer, use `terminal/SerialTerminal.exe`.

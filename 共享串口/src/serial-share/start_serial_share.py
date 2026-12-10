import ctypes
import json
from pathlib import Path
import socket
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
CLI = [str(PYTHON), "-B", str(ROOT / "serial_share.py")]
HOST = "127.0.0.1"
CONTROL_PORT = 2324
TELNET_PORT = 2323


def probe():
    try:
        connection = socket.create_connection((HOST, CONTROL_PORT), timeout=0.3)
    except ConnectionRefusedError:
        return "absent"

    try:
        with connection, connection.makefile("rb") as response:
            connection.sendall(b'SERIAL-SHARE/1 {"op":"status"}\n')
            line = response.readline(4096)
            if line.endswith(b"\n"):
                status = json.loads(line)
                if (
                    isinstance(status, dict)
                    and status.get("service") == "serial-share/1"
                    and status.get("ok") is True
                ):
                    return "ready"
    except (OSError, ValueError):
        pass
    return "occupied"


def ensure_service():
    status = probe()
    if status == "ready":
        return
    if status == "occupied":
        raise RuntimeError(f"Unrecognized service on {HOST}:{CONTROL_PORT}.")

    server = subprocess.Popen(
        [*CLI, "serve"],
        cwd=ROOT,
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        status = probe()
        if status == "ready":
            return
        if status == "occupied":
            raise RuntimeError(f"Unrecognized service on {HOST}:{CONTROL_PORT}.")
        if server.poll() is not None:
            # Another launcher can win the race to bind; keep waiting for its status.
            break
        time.sleep(0.1)

    while time.monotonic() < deadline:
        if probe() == "ready":
            return
        time.sleep(0.1)
    raise RuntimeError(
        f"Serial Share did not start. Run serial-share serve for diagnostics "
        f"and check ports {TELNET_PORT} and {CONTROL_PORT}."
    )


def main(args):
    viewer = bool(args and args[0] == "--viewer")
    try:
        if viewer:
            executable = Path(args[1])
            if not executable.is_file():
                raise RuntimeError("The MobaXterm executable was not found.")
            ensure_service()
            subprocess.Popen(
                [str(executable), "-newtab", f"telnet {HOST} {TELNET_PORT}"],
                cwd=executable.parent,
            )
            return 0
        if args and args[0] in {"status", "open", "read", "send", "close"}:
            if "-h" not in args and "--help" not in args:
                ensure_service()
        return subprocess.call([*CLI, *args])
    except (OSError, RuntimeError) as error:
        if viewer:
            ctypes.windll.user32.MessageBoxW(None, str(error), "Serial Share", 0x10)
        else:
            print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))


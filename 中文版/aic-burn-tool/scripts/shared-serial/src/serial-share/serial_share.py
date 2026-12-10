import argparse
import asyncio
import base64
import json
import re
import sys

HOST = "127.0.0.1"
TELNET_PORT = 2323
CONTROL_PORT = 2324
SERVICE = "serial-share/1"
PREFIX = b"SERIAL-SHARE/1 "
REPLAY_LIMIT = 65536
REQUEST_LIMIT = 65536
ENDINGS = {"crlf": b"\r\n", "cr": b"\r", "lf": b"\n", "none": b""}
IAC, SE, SB, WILL, WONT, DO, DONT = 255, 240, 250, 251, 252, 253, 254


class Terminal:
    def __init__(self, writer):
        self.writer = writer
        self.line = bytearray()
        self.after_cr = False
        self.discard_line = False
        self.escape = False
        self.navigation = False
        self.state = "data"
        self.negotiation = 0
        self.ready = False

    def output(self, data, raw=False):
        if self.writer.is_closing():
            return
        if self.writer.transport.get_write_buffer_size() > 2 * REPLAY_LIMIT:
            self.writer.transport.abort()
            return
        self.writer.write(data if raw else data.replace(b"\xff", b"\xff\xff"))

    def reset_line(self, switching=False):
        had_line = bool(self.line) or self.discard_line
        self.line.clear()
        self.discard_line = had_line and switching
        if had_line:
            self.output(b"\r\x1b[2K")
        if self.discard_line:
            self.output(b"[serial-share] input discarded; press Enter to resume\r\n")

    def input(self, data, bridge):
        for byte in data:
            if self.state == "option":
                command = self.negotiation
                self.state = "data"
                if command == DO and byte in (1, 3, 0):
                    self.ready = True
                elif command == WILL and byte == 0:
                    self.ready = True
                elif command in (DO, WILL):
                    reply = WONT if command == DO else DONT
                    self.output(bytes((IAC, reply, byte)), raw=True)
                continue
            if self.state == "sub":
                if byte == IAC:
                    self.state = "sub_iac"
                continue
            if self.state == "sub_iac":
                self.state = "data" if byte == SE else "sub"
                continue
            if self.state == "iac":
                self.state = "data"
                if byte in (DO, DONT, WILL, WONT):
                    self.state = "option"
                    self.negotiation = byte
                elif byte == SB:
                    self.state = "sub"
                elif byte == 244 and self.ready:
                    self.edit(3, bridge)
                elif byte == 247 and self.ready:
                    self.edit(8, bridge)
                elif byte == IAC and self.ready:
                    self.edit(byte, bridge)
                continue
            if byte == IAC:
                self.state = "iac"
            elif self.ready:
                self.edit(byte, bridge)
            else:
                self.writer.close()
                return

    def edit(self, byte, bridge):
        if self.navigation:
            self.navigation = 32 <= byte < 64
            if byte >= 32:
                return
        if self.escape:
            self.escape = False
            if byte in (ord("["), ord("O")):
                self.navigation = True
                return
        if byte == 27:
            self.escape = True
            return
        if self.after_cr:
            self.after_cr = False
            if byte in (0, 10):
                return
        if byte in (10, 13):
            line = bytes(self.line)
            self.line.clear()
            self.after_cr = byte == 13
            self.output(b"\r\n")
            if not self.discard_line and bridge.port is not None:
                self.send(bridge, line + b"\r\n")
            self.discard_line = False
        elif self.discard_line:
            if byte == 3:
                self.reset_line()
        elif byte == 3:
            self.reset_line()
            self.output(b"^C\r\n")
            self.send(bridge, b"\x03")
        elif byte in (8, 127):
            if self.line:
                while self.line[-1] & 0xc0 == 0x80:
                    self.line.pop()
                    if not self.line:
                        break
                if self.line:
                    self.line.pop()
                self.output(b"\b \b")
        elif byte >= 32 and bridge.port is not None:
            if len(self.line) == 4096:
                self.line.clear()
                self.discard_line = True
                self.output(b"\r\n[serial-share] input too long; line discarded\r\n")
            else:
                self.line.append(byte)
                self.output(bytes((byte,)))

    def send(self, bridge, data):
        try:
            bridge.write(data)
        except ValueError as exc:
            self.output(f"\r\n[serial-share] {exc}\r\n".encode())


class Bridge:
    def __init__(self, open_port, replay_limit=REPLAY_LIMIT):
        self.open_port = open_port
        self.replay_limit = replay_limit
        self.replay = bytearray()
        self.cursor = 0
        self.generation = 0
        self.viewers = set()
        self.control_writers = set()
        self.port = None
        self.name = None
        self.baud = None
        self.last_error = None

    async def start(self, telnet_port=TELNET_PORT, control_port=CONTROL_PORT):
        self.telnet_server = await asyncio.start_server(self.terminal, HOST, telnet_port)
        try:
            self.control_server = await asyncio.start_server(
                self.control, HOST, control_port, limit=REQUEST_LIMIT
            )
        except BaseException:
            self.telnet_server.close()
            await self.telnet_server.wait_closed()
            raise
        self.telnet_port = self.telnet_server.sockets[0].getsockname()[1]
        self.control_port = self.control_server.sockets[0].getsockname()[1]
        self.poller = asyncio.create_task(self.poll())

    async def stop(self):
        self.telnet_server.close()
        self.control_server.close()
        self.poller.cancel()
        await asyncio.gather(self.poller, return_exceptions=True)
        self.change_port(None, None, None)
        writers = [viewer.writer for viewer in self.viewers] + list(self.control_writers)
        for writer in writers:
            writer.transport.abort()
        await asyncio.gather(self.telnet_server.wait_closed(), self.control_server.wait_closed())

    def change_port(self, port, name, baud, reason=None):
        previous = self.port
        self.port, self.name, self.baud = port, name, baud
        self.last_error = reason
        self.generation += 1
        self.replay.clear()
        if previous is not None:
            try:
                previous.close()
            except OSError:
                pass
        for viewer in self.viewers:
            viewer.reset_line(switching=True)
            viewer.output(self.banner())

    def banner(self):
        state = f"{self.name} at {self.baud} baud" if self.port else "serial port closed"
        if self.last_error:
            state += f" ({self.last_error})"
        return f"\r\n[serial-share] {state}\r\n".encode()

    async def terminal(self, reader, writer):
        viewer = Terminal(writer)
        self.viewers.add(viewer)
        try:
            viewer.output(bytes((IAC, WILL, 1, IAC, WILL, 3, IAC, WILL, 0, IAC, DO, 0)), raw=True)
            viewer.output(self.banner())
            viewer.output(bytes(self.replay))
            while data := await reader.read(4096):
                viewer.input(data, self)
        except ConnectionError:
            pass
        finally:
            self.viewers.discard(viewer)
            writer.close()

    async def poll(self):
        while True:
            if self.port is not None:
                try:
                    waiting = self.port.in_waiting
                    data = self.port.read(min(waiting, 16384)) if waiting else b""
                except OSError:
                    self.change_port(None, None, None, "serial read failed")
                else:
                    self.replay.extend(data)
                    del self.replay[:-self.replay_limit]
                    self.cursor += len(data)
                    if data:
                        for viewer in self.viewers:
                            viewer.output(data)
            await asyncio.sleep(0.01)

    def write(self, data):
        if self.port is None:
            raise ValueError("no serial port open")
        try:
            if self.port.write(data) != len(data):
                raise OSError("partial write")
        except OSError:
            self.change_port(None, None, None, "serial write failed")
            raise ValueError("serial write failed; delivery may be partial") from None

    def dispatch(self, request, arrival_generation):
        op = request.get("op")
        if op == "status":
            return dict(port=self.name, baud=self.baud, viewers=len(self.viewers),
                        generation=self.generation, cursor=self.cursor, error=self.last_error)
        if op == "open":
            name = request.get("port")
            baud = request.get("baud")
            if not isinstance(name, str) or not re.fullmatch(r"COM[1-9][0-9]{0,4}", name, re.I):
                raise ValueError("expected a Windows COM port such as COM3")
            if type(baud) is not int or not 1 <= baud <= 4000000:
                raise ValueError("baud must be an integer from 1 to 4000000")
            name = name.upper()
            if (self.name, self.baud) == (name, baud):
                return self.dispatch({"op": "status"}, arrival_generation)
            previous_baud = self.baud if self.name == name else None
            if previous_baud is not None:
                self.change_port(None, None, None)
            try:
                port = self.open_port(name, baud)
            except (OSError, ValueError):
                message = f"could not open {name} at {baud} baud"
                if previous_baud is not None:
                    try:
                        restored = self.open_port(name, previous_baud)
                    except (OSError, ValueError):
                        message += "; previous baud could not be restored"
                        self.change_port(None, None, None, "serial open failed")
                    else:
                        self.change_port(restored, name, previous_baud)
                        message += f"; restored {previous_baud} baud"
                raise ValueError(message) from None
            self.change_port(port, name, baud)
            return self.dispatch({"op": "status"}, arrival_generation)
        if op == "close":
            self.change_port(None, None, None)
            return {}
        if op == "send":
            if arrival_generation != self.generation or request.get(
                "generation", arrival_generation
            ) != self.generation:
                raise ValueError("serial selection changed")
            command, ending = request.get("text"), request.get("ending", "crlf")
            if not isinstance(command, str) or not isinstance(ending, str) or ending not in ENDINGS:
                raise ValueError("expected text and a valid line ending")
            data = command.encode() + ENDINGS[ending]
            if len(data) > 4096:
                raise ValueError("serial write exceeds 4096 bytes")
            self.write(data)
            return dict(written=len(data), generation=self.generation, cursor=self.cursor)
        if op == "read":
            size, cursor = request.get("size", 4096), request.get("cursor")
            if type(size) is not int or not 0 <= size <= self.replay_limit:
                raise ValueError(f"size must be from 0 to {self.replay_limit}")
            if cursor is not None and (type(cursor) is not int or not 0 <= cursor <= self.cursor):
                raise ValueError("cursor is outside the current server range")
            start = self.cursor - len(self.replay)
            if cursor is None:
                data = self.replay[-size:] if size else b""
                end = self.cursor
            else:
                offset = max(0, cursor - start)
                data = self.replay[offset:offset + size]
                end = max(start, cursor) + len(data)
            return dict(data=base64.b64encode(data).decode(), cursor=end,
                        generation=self.generation, truncated=cursor is not None and cursor < start)
        raise ValueError("unknown operation")

    async def wait_for_human(self, reader, arrival_generation):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 1.5
        disconnected = asyncio.create_task(reader.read(1))
        try:
            while any(viewer.line for viewer in self.viewers):
                if arrival_generation != self.generation:
                    raise ValueError("serial selection changed")
                if disconnected.done():
                    raise ConnectionError("control client disconnected")
                if loop.time() >= deadline:
                    raise ValueError("terminal editing in progress")
                await asyncio.sleep(0.01)
            if disconnected.done():
                raise ConnectionError("control client disconnected")
        finally:
            disconnected.cancel()
            # No await here. The caller must dispatch before another viewer edits.

    async def control(self, reader, writer):
        self.control_writers.add(writer)
        arrival_generation = self.generation
        try:
            line = await asyncio.wait_for(reader.readline(), 2)
            if not line.startswith(PREFIX) or not line.endswith(b"\n"):
                return
            try:
                request = json.loads(line[len(PREFIX):])
                if not isinstance(request, dict):
                    raise ValueError("expected a request object")
                if request.get("op") == "send" and any(viewer.line for viewer in self.viewers):
                    await self.wait_for_human(reader, arrival_generation)
                payload = self.dispatch(request, arrival_generation)
                response = dict(ok=True, **payload)
            except (ValueError, RecursionError) as exc:
                response = dict(ok=False, error=str(exc))
            writer.write(json.dumps(dict(service=SERVICE, **response)).encode() + b"\n")
            await writer.drain()
        except (OSError, TimeoutError, ValueError):
            pass
        finally:
            self.control_writers.discard(writer)
            writer.close()


async def control_client(port, request):
    async with asyncio.timeout(5):
        reader, writer = await asyncio.open_connection(HOST, port, limit=2 * REPLAY_LIMIT)
        try:
            writer.write(PREFIX + json.dumps(request).encode() + b"\n")
            await writer.drain()
            response = json.loads(await reader.readline())
            if not isinstance(response, dict) or response.get("service") != SERVICE:
                raise ValueError("serial-share service identity mismatch")
            return response
        finally:
            writer.close()
            await writer.wait_closed()


async def serve():
    import serial

    def open_port(name, baud):
        return serial.Serial(name, baud, timeout=0, write_timeout=0.25)

    bridge = Bridge(open_port)
    await bridge.start()
    try:
        await asyncio.Future()
    finally:
        await bridge.stop()


def main():
    parser = argparse.ArgumentParser(description="Windows shared serial terminal")
    commands = parser.add_subparsers(dest="op", required=True)
    for operation in ("serve", "status", "list", "close"):
        commands.add_parser(operation)
    opening = commands.add_parser("open")
    opening.add_argument("port")
    opening.add_argument("--baud", type=int, default=115200)
    sending = commands.add_parser("send")
    sending.add_argument("text")
    sending.add_argument("--ending", choices=ENDINGS, default="crlf")
    sending.add_argument("--generation", type=int, default=argparse.SUPPRESS)
    reading = commands.add_parser("read")
    reading.add_argument("--bytes", type=int, default=4096, dest="size")
    reading.add_argument("--cursor", type=int)
    reading.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    try:
        if args.op == "serve":
            asyncio.run(serve())
            return 0
        if args.op == "list":
            from serial.tools.list_ports import comports
            for port in sorted(comports()):
                print(f"{port.device}\t{port.description}")
            return 0
        request = vars(args)
        as_json = request.pop("as_json", False)
        result = asyncio.run(control_client(CONTROL_PORT, request))
        if not result["ok"]:
            print(result["error"], file=sys.stderr)
            return 1
        if args.op == "read" and not as_json:
            sys.stdout.buffer.write(base64.b64decode(result["data"]))
        else:
            print(json.dumps(result))
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, TimeoutError, ValueError, ImportError) as exc:
        print(f"serial-share: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())


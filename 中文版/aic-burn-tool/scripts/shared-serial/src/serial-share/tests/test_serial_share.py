import asyncio
import base64
import json
import unittest

from serial_share import Bridge, control_client


class FakePort:
    def __init__(self, fail=False):
        self.incoming = bytearray()
        self.writes = []
        self.closed = False
        self.fail = fail

    @property
    def in_waiting(self):
        if self.fail:
            raise OSError("disconnected")
        return len(self.incoming)

    def read(self, size):
        data = bytes(self.incoming[:size])
        del self.incoming[:size]
        return data

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def close(self):
        self.closed = True


class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ports = {}

        def open_port(name, baud):
            if name == "COM9" or baud == 123:
                raise OSError("busy")
            port = FakePort()
            self.ports[name] = port
            return port

        self.bridge = Bridge(open_port, replay_limit=8)
        await self.bridge.start(0, 0)
        self.addAsyncCleanup(self.bridge.stop)

    async def control(self, op, **fields):
        return await control_client(self.bridge.control_port, dict(op=op, **fields))

    async def terminal(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.bridge.telnet_port)

        async def cleanup():
            writer.close()
            await writer.wait_closed()

        self.addAsyncCleanup(cleanup)
        writer.write(bytes((255, 253, 1)))
        await writer.drain()
        await self.expect(reader, b"serial-share")
        return reader, writer

    async def expect(self, reader, marker):
        return await asyncio.wait_for(reader.readuntil(marker), 2)

    async def test_switch_preserves_viewer_and_discards_edit(self):
        reader, writer = await self.terminal()
        self.assertTrue((await self.control("open", port="COM1", baud=115200))["ok"])
        await self.expect(reader, b"COM1")
        writer.write(b"stale")
        await writer.drain()
        await self.expect(reader, b"stale")
        self.assertTrue((await self.control("open", port="COM2", baud=115200))["ok"])
        await self.expect(reader, b"COM2")
        writer.write(b"\r\nnewx\x7f\r\n")
        await writer.drain()
        await self.expect(reader, b"newx")
        await asyncio.sleep(0.05)
        self.assertTrue(self.ports["COM1"].closed)
        self.assertEqual(self.ports["COM2"].writes, [b"new\r\n"])

    async def test_replay_cursor_and_iac_escape(self):
        await self.control("open", port="COM1", baud=115200)
        self.ports["COM1"].incoming.extend(b"prefix-12345\xffend")
        await asyncio.sleep(0.05)
        result = await self.control("read", size=8)
        self.assertEqual(base64.b64decode(result["data"]), b"2345\xffend")
        reader, _ = await self.terminal()
        await self.expect(reader, b"2345\xff\xffend")
        self.ports["COM1"].incoming.extend(b"next")
        await self.expect(reader, b"next")
        new = await self.control("read", size=8, cursor=result["cursor"])
        self.assertEqual(base64.b64decode(new["data"]), b"next")

    async def test_agent_send_preserves_partial_human_input(self):
        await self.control("open", port="COM1", baud=115200)
        reader, writer = await self.terminal()
        writer.write(b"hu")
        await writer.drain()
        await self.expect(reader, b"hu")
        agent = asyncio.create_task(self.control("send", text="agent", ending="cr"))
        await asyncio.sleep(0.05)
        self.assertFalse(agent.done())
        self.assertEqual(self.ports["COM1"].writes, [])
        writer.write(b"man\r\x00\x03")
        await writer.drain()
        await self.expect(reader, b"^C")
        self.assertTrue((await agent)["ok"])
        self.assertEqual(self.ports["COM1"].writes, [b"human\r\n", b"\x03", b"agent\r"])

    async def test_open_failure_keeps_previous_port_and_unplug_closes_it(self):
        await self.control("open", port="COM1", baud=115200)
        self.assertFalse((await self.control("open", port="COM9", baud=115200))["ok"])
        self.assertFalse((await self.control("open", port="socket://example", baud=115200))["ok"])
        self.assertEqual((await self.control("status"))["port"], "COM1")
        self.ports["COM1"].fail = True
        await asyncio.sleep(0.05)
        self.assertIsNone((await self.control("status"))["port"])
        self.assertTrue(self.ports["COM1"].closed)

    async def test_queued_send_cancels_at_port_switch(self):
        await self.control("open", port="COM1", baud=115200)
        reader, writer = await self.terminal()
        writer.write(b"pending")
        await writer.drain()
        await self.expect(reader, b"pending")
        agent = asyncio.create_task(self.control("send", text="agent"))
        await asyncio.sleep(0.05)
        self.assertTrue((await self.control("open", port="COM2", baud=115200))["ok"])
        await self.expect(reader, b"COM2")
        self.assertFalse((await agent)["ok"])
        writer.write(b"old-suffix\r\n\r\n")
        await writer.drain()
        await asyncio.sleep(0.05)
        self.assertEqual(self.ports["COM1"].writes, [])
        self.assertEqual(self.ports["COM2"].writes, [b"\r\n"])

    async def test_navigation_does_not_enter_text(self):
        await self.control("open", port="COM1", baud=115200)
        reader, writer = await self.terminal()
        writer.write(b"first\x1b[A\x1bOD\x1b[3~\r\n")
        await writer.drain()
        await self.expect(reader, b"first\r\n")
        self.assertEqual(self.ports["COM1"].writes, [b"first\r\n"])

    async def test_failed_baud_change_restores_previous_settings(self):
        await self.control("open", port="COM1", baud=115200)
        original = self.ports["COM1"]
        result = await self.control("open", port="COM1", baud=123)
        self.assertFalse(result["ok"])
        status = await self.control("status")
        self.assertTrue(original.closed)
        self.assertEqual((status["port"], status["baud"]), ("COM1", 115200))

    async def test_overflow_discards_whole_line(self):
        await self.control("open", port="COM1", baud=115200)
        reader, writer = await self.terminal()
        writer.write(b"x" * 4097 + b"\r\nvalid\r\n")
        await writer.drain()
        await self.expect(reader, b"input too long")
        await self.expect(reader, b"valid")
        self.assertEqual(self.ports["COM1"].writes, [b"valid\r\n"])

    async def test_http_cannot_write_to_telnet(self):
        await self.control("open", port="COM1", baud=115200)
        reader, writer = await asyncio.open_connection("127.0.0.1", self.bridge.telnet_port)
        try:
            writer.write(b"POST / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            await writer.drain()
            await asyncio.wait_for(reader.read(), 2)
            self.assertEqual(self.ports["COM1"].writes, [])
        finally:
            writer.close()
            await writer.wait_closed()

    async def test_http_control_cannot_write(self):
        _, writer = await asyncio.open_connection("127.0.0.1", self.bridge.control_port)
        writer.write(b"POST / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()
        await asyncio.sleep(0.05)
        self.assertEqual(self.ports, {})


import io
import unittest
from unittest.mock import patch

import start_serial_share as launcher


class LauncherTests(unittest.TestCase):
    def test_probe_requires_service_identity(self):
        with patch.object(launcher.socket, "create_connection") as connect:
            connection = connect.return_value
            connection.makefile.return_value.__enter__.return_value = io.BytesIO(b'{"ok":true}\n')
            self.assertEqual(launcher.probe(), "occupied")
            connection.makefile.return_value.__enter__.return_value = io.BytesIO(
                b'{"service":"serial-share/1","ok":true}\n'
            )
            self.assertEqual(launcher.probe(), "ready")
            connection.sendall.assert_called_with(b'SERIAL-SHARE/1 {"op":"status"}\n')

    def test_foreign_control_listener_prevents_start(self):
        with patch.object(launcher, "probe", return_value="occupied"):
            with patch.object(launcher.subprocess, "Popen") as popen:
                with self.assertRaises(RuntimeError):
                    launcher.ensure_service()
        popen.assert_not_called()

    def test_start_waits_for_identified_protocol_response(self):
        with patch.object(launcher, "probe", side_effect=["absent", "absent", "ready"]):
            with patch.object(launcher.subprocess, "Popen") as popen:
                popen.return_value.poll.return_value = None
                launcher.ensure_service()
        self.assertEqual(popen.call_args.args[0][-1], "serve")

    def test_cli_forwards_arguments_and_exit_status(self):
        with patch.object(launcher, "ensure_service") as ensure:
            with patch.object(launcher.subprocess, "call", return_value=7) as call:
                self.assertEqual(launcher.main(["send", "a b"]), 7)
        ensure.assert_called_once()
        self.assertEqual(call.call_args.args[0][-2:], ["send", "a b"])


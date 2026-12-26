"""Prueba el único punto de entrada del receptor."""

from __future__ import annotations

import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests._support import FakeRawOutputStream  # noqa: F401  (instala el doble)

import receptor


class FakeTrayApp:
    """Sustituye a pystray: ejecuta el setup y espera a que el worker pare."""

    instances: list["FakeTrayApp"] = []

    def __init__(self, *, on_stop, log_path, log_directory) -> None:
        self.on_stop = on_stop
        self.log_path = log_path
        self.log_directory = log_directory
        self.icon = types.SimpleNamespace(visible=False)
        self.stopped = threading.Event()
        self.stop_calls = 0
        FakeTrayApp.instances.append(self)

    def run(self, *, setup=None) -> None:
        assert setup is not None
        setup(self.icon)
        if not self.stopped.wait(timeout=2.0):
            raise AssertionError("La bandeja no se detuvo tras terminar la recepción")

    def start(self, *, setup=None) -> None:
        assert setup is not None
        setup(self.icon)

    def stop(self) -> None:
        self.stop_calls += 1
        self.stopped.set()


class ListenerTest(unittest.TestCase):
    def setUp(self) -> None:
        FakeTrayApp.instances.clear()

    def _start(self, serve_side_effect=None):
        player = mock.Mock()
        receiver = mock.Mock()
        receiver.address = ("0.0.0.0", receptor.DEFAULT_PORT)
        if serve_side_effect is not None:
            receiver.serve_forever.side_effect = serve_side_effect

        patches = [
            mock.patch.object(
                receptor,
                "resolve_cable_output",
                return_value=(3, 48000, 2),
            ),
            mock.patch.object(
                receptor.sd,
                "query_devices",
                return_value={"name": "CABLE Input"},
            ),
            mock.patch.object(
                receptor,
                "CableStreamPlayer",
                return_value=player,
            ),
            mock.patch.object(
                receptor,
                "UdpAudioReceiver",
                return_value=receiver,
            ),
            mock.patch.object(receptor, "TrayApp", FakeTrayApp),
            mock.patch.object(
                receptor,
                "log_file_path",
                return_value=Path("C:/logs/receptor.log"),
            ),
            mock.patch.object(
                receptor,
                "log_directory",
                return_value=Path("C:/logs"),
            ),
        ]
        started = []
        for patcher in patches:
            started.append(patcher.start())
            self.addCleanup(patcher.stop)
        return player, receiver, started[2], started[3]

    def test_listen_uses_protocol_defaults_and_keeps_tray_until_receiver_ends(self) -> None:
        player, receiver, player_cls, receiver_cls = self._start()

        receptor._listen()

        player_cls.assert_called_once_with(
            device=3,
            sample_rate=48000,
            channels=2,
        )
        receiver_cls.assert_called_once_with(
            player,
            host="0.0.0.0",
            port=receptor.DEFAULT_PORT,
        )
        player.start.assert_called_once_with()
        receiver.serve_forever.assert_called_once_with()
        receiver.close.assert_called_once_with()
        player.close.assert_called_once_with()
        player.report.assert_called_once_with()

        tray = FakeTrayApp.instances[-1]
        self.assertTrue(tray.icon.visible)
        self.assertEqual(tray.on_stop, receiver.close)
        self.assertEqual(tray.log_path, Path("C:/logs/receptor.log"))
        self.assertEqual(tray.log_directory, Path("C:/logs"))
        self.assertGreaterEqual(tray.stop_calls, 1)

    def test_listen_closes_resources_and_reraises_when_reception_fails(self) -> None:
        player, receiver, _player_cls, _receiver_cls = self._start(
            serve_side_effect=OSError("socket roto")
        )

        with self.assertRaisesRegex(OSError, "socket roto"):
            receptor._listen()

        receiver.close.assert_called()
        player.close.assert_called_once_with()
        player.report.assert_called_once_with()
        self.assertGreaterEqual(FakeTrayApp.instances[-1].stop_calls, 1)

    def test_keyboard_interrupt_while_waiting_closes_resources(self) -> None:
        player, receiver, _player_cls, _receiver_cls = self._start()

        with mock.patch.object(
            receptor,
            "_wait_until_finished",
            side_effect=KeyboardInterrupt,
        ):
            with self.assertRaises(KeyboardInterrupt):
                receptor._listen()

        receiver.close.assert_called()
        player.close.assert_called_once_with()
        player.report.assert_called_once_with()
        self.assertGreaterEqual(FakeTrayApp.instances[-1].stop_calls, 1)

    def test_start_failure_closes_player_without_creating_tray(self) -> None:
        player = mock.Mock()
        player.start.side_effect = RuntimeError("VB-CABLE no responde")

        with mock.patch.object(
            receptor,
            "resolve_cable_output",
            return_value=(3, 48000, 2),
        ):
            with mock.patch.object(
                receptor.sd,
                "query_devices",
                return_value={"name": "CABLE Input"},
            ):
                with mock.patch.object(
                    receptor,
                    "CableStreamPlayer",
                    return_value=player,
                ):
                    with mock.patch.object(receptor, "TrayApp") as tray_cls:
                        with self.assertRaisesRegex(RuntimeError, "VB-CABLE no responde"):
                            receptor._listen()

        player.close.assert_called_once_with()
        tray_cls.assert_not_called()


class EntryPointTest(unittest.TestCase):
    def test_clean_run_returns_zero(self) -> None:
        with mock.patch.object(receptor, "configure_logging") as configure:
            with mock.patch.object(receptor, "_listen"):
                result = receptor.main()

        self.assertEqual(result, 0)
        configure.assert_called_once_with()

    def test_keyboard_interrupt_ends_cleanly(self) -> None:
        with mock.patch.object(receptor, "configure_logging"):
            with mock.patch.object(receptor, "_listen", side_effect=KeyboardInterrupt):
                result = receptor.main()

        self.assertEqual(result, 0)

    def test_fatal_error_opens_a_dialog_and_fails(self) -> None:
        with mock.patch.object(receptor, "configure_logging"):
            with mock.patch.object(
                receptor,
                "_listen",
                side_effect=RuntimeError("sin VB-CABLE"),
            ):
                with mock.patch.object(receptor, "_show_error") as show_error:
                    result = receptor.main()

        self.assertEqual(result, 1)
        show_error.assert_called_once_with("sin VB-CABLE")


if __name__ == "__main__":
    unittest.main()

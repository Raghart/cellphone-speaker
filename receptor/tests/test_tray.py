"""Prueba la bandeja del sistema sin depender de Windows ni de pystray real."""

from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import tray


class FakeMenuItem:
    def __init__(self, text, action, default=False) -> None:
        self.text = text
        self.action = action
        self.default = default


class FakeMenu:
    SEPARATOR = object()

    def __init__(self, *items) -> None:
        self.items = items


class FakeIcon:
    def __init__(self, name, image, title, menu) -> None:
        self.name = name
        self.image = image
        self.title = title
        self.menu = menu
        self.visible = False
        self.setup = None
        self.notifications: list[tuple[str, str | None]] = []
        self.stop_calls = 0

    def run(self, *, setup=None) -> None:
        self.setup = setup

    def run_detached(self, *, setup=None) -> None:
        self.setup = setup
        if setup is not None:
            setup(self)

    def stop(self) -> None:
        self.stop_calls += 1

    def notify(self, message, title=None) -> None:
        self.notifications.append((message, title))


def fake_pystray() -> types.ModuleType:
    module = types.ModuleType("pystray")
    module.Menu = FakeMenu
    module.MenuItem = FakeMenuItem
    module.Icon = FakeIcon
    return module


class TrayAppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log_dir = Path(self.temp.name)
        self.log_path = self.log_dir / "receptor.log"
        self.icon_path = Path("icono.png")
        self.on_stop = mock.Mock()

    def _make_app(self) -> tray.TrayApp:
        return tray.TrayApp(
            on_stop=self.on_stop,
            log_path=self.log_path,
            log_directory=self.log_dir,
            icon_path=self.icon_path,
        )

    def test_run_builds_icon_from_circular_asset_and_menu(self) -> None:
        image = object()
        setup = mock.Mock()
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(
                tray,
                "_load_tray_image",
                return_value=image,
            ) as load_image:
                app = self._make_app()
                app.run(setup=setup)

        load_image.assert_called_once_with(self.icon_path)
        icon = app._icon
        self.assertEqual(icon.title, "PocketMic")
        self.assertIs(icon.image, image)
        self.assertIs(icon.setup, setup)

        labels = [
            item.text if isinstance(item, FakeMenuItem) else item
            for item in icon.menu.items
        ]
        self.assertEqual(
            labels,
            [
                "Abrir log",
                "Abrir carpeta del log",
                FakeMenu.SEPARATOR,
                "Detener receptor",
            ],
        )
        self.assertTrue(icon.menu.items[0].default)

    def test_start_runs_detached_and_invokes_setup(self) -> None:
        setup = mock.Mock()
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                app = self._make_app()
                app.start(setup=setup)

        setup.assert_called_once_with(app._icon)

    def test_open_log_opens_existing_file_by_default(self) -> None:
        self.log_path.write_text("contenido", encoding="utf-8")
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                with mock.patch.object(tray, "_open_path") as open_path:
                    app = self._make_app()
                    app.run()
                    app._icon.menu.items[0].action(app._icon, None)

        open_path.assert_called_once_with(self.log_path)

    def test_open_log_notifies_when_file_does_not_exist(self) -> None:
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                with mock.patch.object(tray, "_open_path") as open_path:
                    app = self._make_app()
                    app.run()
                    app._icon.menu.items[0].action(app._icon, None)

        open_path.assert_not_called()
        self.assertEqual(len(app._icon.notifications), 1)
        self.assertIn("código fuente", app._icon.notifications[0][0])

    def test_open_log_directory_opens_existing_folder(self) -> None:
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                with mock.patch.object(tray, "_open_path") as open_path:
                    app = self._make_app()
                    app.run()
                    app._icon.menu.items[1].action(app._icon, None)

        open_path.assert_called_once_with(self.log_dir)

    def test_open_failure_notifies_instead_of_crashing_tray(self) -> None:
        self.log_path.write_text("contenido", encoding="utf-8")
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                with mock.patch.object(
                    tray,
                    "_open_path",
                    side_effect=OSError("sin asociación"),
                ):
                    app = self._make_app()
                    app.run()
                    with self.assertLogs("tray", level="WARNING") as logs:
                        app._icon.menu.items[0].action(app._icon, None)

        self.assertEqual(len(app._icon.notifications), 1)
        self.assertIn("sin asociación", app._icon.notifications[0][0])
        self.assertIn("No pude abrir", logs.output[0])

    def test_stop_action_calls_receiver_stop(self) -> None:
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                app = self._make_app()
                app.run()
                app._icon.menu.items[3].action(app._icon, None)

        self.on_stop.assert_called_once_with()

    def test_stop_removes_icon_only_after_run(self) -> None:
        with mock.patch.dict(sys.modules, {"pystray": fake_pystray()}):
            with mock.patch.object(tray, "_load_tray_image", return_value=object()):
                app = self._make_app()
                app.stop()
                app.run()
                app.stop()

        self.assertEqual(app._icon.stop_calls, 1)

    def test_tray_icon_asset_is_packaged(self) -> None:
        expected = Path(tray.__file__).resolve().parent / "assets" / "pocketMicLogo.png"
        self.assertEqual(tray.tray_icon_path(), expected)
        self.assertTrue(expected.is_file())


if __name__ == "__main__":
    unittest.main()

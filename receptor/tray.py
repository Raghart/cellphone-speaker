"""Bandeja del sistema del receptor para detenerlo o abrir su log."""

from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable

APP_NAME = "PocketMic"
TRAY_ICON_ID = "pocketmic-receptor"
TRAY_ICON_FILE = "pocketMicLogo.png"

_logger = logging.getLogger(__name__)


def tray_icon_path() -> Path:
    """Ruta del icono circular empaquetado con el receptor."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / TRAY_ICON_FILE


def _load_tray_image(path: Path) -> Any:
    from PIL import Image

    with Image.open(path) as image:
        return image.convert("RGBA").copy()


def _open_path(path: Path) -> None:
    if sys.platform != "win32":
        raise OSError("Abrir archivos con la aplicación predeterminada solo está disponible en Windows.")
    os.startfile(str(path))  # type: ignore[attr-defined]


class TrayApp:
    """Icono de la bandeja con menú para abrir el log y parar la recepción."""

    def __init__(
        self,
        *,
        on_stop: Callable[[], None],
        log_path: Path,
        log_directory: Path,
        icon_path: Path | None = None,
    ) -> None:
        self._on_stop = on_stop
        self._log_path = log_path
        self._log_directory = log_directory
        self._icon_path = icon_path or tray_icon_path()
        self._icon: Any = None
        self._started = False
        self._ready = threading.Event()

    def run(self, *, setup: Callable[[Any], None] | None = None) -> None:
        """Muestra la bandeja y cede el hilo principal a su bucle de mensajes."""
        if self._icon is None:
            self._icon = self._create_icon()
        self._icon.run(setup=setup)

    def start(self, *, setup: Callable[[Any], None] | None = None) -> None:
        """Muestra la bandeja sin bloquear el hilo principal."""
        if self._icon is None:
            self._icon = self._create_icon()
        self._ready.clear()

        def mark_ready(icon: Any) -> None:
            self._ready.set()
            if setup is not None:
                setup(icon)

        self._icon.run_detached(setup=mark_ready)
        self._started = True
        self._ready.wait()

    def stop(self) -> None:
        """Quita el icono y termina el bucle de la bandeja."""
        if self._icon is not None:
            if self._started and not self._ready.is_set():
                self._ready.wait(timeout=5.0)
            self._icon.stop()

    def _create_icon(self) -> Any:
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("Abrir log", self._on_open_log, default=True),
            pystray.MenuItem("Abrir carpeta del log", self._on_open_log_directory),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Detener receptor", self._on_stop_requested),
        )
        image = _load_tray_image(self._icon_path)
        return pystray.Icon(TRAY_ICON_ID, image, APP_NAME, menu)

    def _on_open_log(self, _icon: Any = None, _item: Any = None) -> None:
        if not self._log_path.is_file():
            self._notify(
                "Todavía no hay archivo de log; al ejecutar desde el código fuente "
                "los mensajes van a la consola."
            )
            return
        self._open(self._log_path)

    def _on_open_log_directory(self, _icon: Any = None, _item: Any = None) -> None:
        if not self._log_directory.is_dir():
            self._notify("Todavía no existe la carpeta del log.")
            return
        self._open(self._log_directory)

    def _on_stop_requested(self, _icon: Any = None, _item: Any = None) -> None:
        _logger.info("Deteniendo receptor desde la bandeja del sistema")
        try:
            self._on_stop()
        except Exception:
            _logger.exception("No pude detener el receptor desde la bandeja")
            self._notify("No se pudo detener el receptor; revisa el log.")

    def _open(self, path: Path) -> None:
        try:
            _open_path(path)
        except OSError as error:
            _logger.warning("No pude abrir %s: %s", path, error)
            self._notify(f"No pude abrir {path}: {error}")

    def _notify(self, message: str) -> None:
        if self._icon is not None:
            self._icon.notify(message, APP_NAME)

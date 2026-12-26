# Receptor de audio: escucha al emisor por UDP y reproduce en VB-CABLE.

from __future__ import annotations

import logging
import sys
import threading
from typing import Any

import sounddevice as sd

from audio.playback import CableStreamPlayer
from audio.vb_cable import resolve_cable_output
from log_config import configure_logging, log_directory, log_file_path
from net.udp_receiver import UdpAudioReceiver
from protocol import DEFAULT_PORT, SAMPLE_RATE
from tray import TrayApp

HOST = "0.0.0.0"

_logger = logging.getLogger(__name__)


def _show_error(message: str) -> None:
    """Avisa de un error fatal con un cuadro de diálogo nativo de Windows."""
    if sys.platform != "win32":
        return

    import ctypes

    ctypes.windll.user32.MessageBoxW(
        None,
        message,
        "PocketMic",
        0x00000010,  # MB_ICONERROR
    )


def _start_receiver() -> tuple[CableStreamPlayer, UdpAudioReceiver]:
    """Abre VB-CABLE y deja el socket UDP listo para recibir."""
    device, sample_rate, channels = resolve_cable_output(
        required_sample_rate=SAMPLE_RATE,
    )
    info = sd.query_devices(device)
    _logger.info(
        "Salida VB-CABLE: %s (índice %s), %s Hz, %s canal(es)",
        info["name"],
        device,
        sample_rate,
        channels,
    )

    player = CableStreamPlayer(
        device=device,
        sample_rate=sample_rate,
        channels=channels,
    )
    receiver: UdpAudioReceiver | None = None

    try:
        player.start()
        receiver = UdpAudioReceiver(
            player,
            host=HOST,
            port=DEFAULT_PORT,
        )
        _logger.info(
            "Receptor escuchando en %s:%s",
            receiver.address[0],
            receiver.address[1],
        )
    except Exception:
        if receiver is not None:
            receiver.close()
        player.close()
        raise

    return player, receiver


def _wait_until_finished(finished: threading.Event) -> None:
    """Espera en el hilo principal para poder atender Ctrl+C."""
    while not finished.wait(timeout=0.2):
        pass


def _listen() -> None:
    """Atiende al emisor y mantiene la bandeja hasta que el usuario pare."""
    player, receiver = _start_receiver()
    failure: list[BaseException] = []
    worker: threading.Thread | None = None
    finished = threading.Event()
    tray = TrayApp(
        on_stop=receiver.close,
        log_path=log_file_path(),
        log_directory=log_directory(),
    )

    def serve() -> None:
        try:
            receiver.serve_forever()
        except BaseException as error:
            failure.append(error)
        finally:
            finished.set()
            tray.stop()

    def setup(icon: Any) -> None:
        nonlocal worker
        icon.visible = True
        worker = threading.Thread(target=serve, name="udp-receiver", daemon=True)
        worker.start()

    try:
        tray.start(setup=setup)
        _wait_until_finished(finished)
    finally:
        tray.stop()
        receiver.close()
        if worker is not None:
            worker.join(timeout=2.0)
            if worker.is_alive():
                _logger.warning("El hilo de recepción no terminó al cerrar el socket")
        player.close()
        player.report()

    if failure:
        raise failure[0]


def main() -> int:
    """Arranca el receptor y solo avisa al usuario si no puede funcionar."""
    configure_logging()
    _logger.info("Iniciando receptor")
    try:
        _listen()
    except KeyboardInterrupt:
        _logger.info("Receptor detenido por el usuario")
        return 0
    except Exception as error:
        _logger.exception("Error fatal: %s", error)
        _show_error(str(error))
        return 1

    _logger.info("Receptor detenido")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Genera los archivos de protocolo del receptor y del emisor.

La fuente de verdad es `protocol.json` en la raíz del repositorio. Este script
escribe `receptor/protocol.py` y `mobile_emisor/lib/audio/audio_protocol.dart`
a partir de ese JSON. Usa solo la librería estándar de Python.

Uso:
    python tools/generate_protocol.py           # regenera ambos archivos
    python tools/generate_protocol.py --check   # falla si están desactualizados
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_JSON = ROOT / "protocol.json"

REQUIRED_KEYS = {
    "sample_rate",
    "channels",
    "bits_per_sample",
    "packet_duration_ms",
    "port",
    "ping_packet",
    "pong_packet",
    "heartbeat_interval_ms",
    "heartbeat_timeout_ms",
}
INT_KEYS = REQUIRED_KEYS - {"ping_packet", "pong_packet"}
PACKET_KEYS = ("ping_packet", "pong_packet")


def _require_positive_int(spec: dict[str, Any], key: str) -> int:
    value = spec[key]
    if type(value) is not int or value <= 0:
        raise ValueError(f"`{key}` debe ser un entero positivo.")
    return value


def validate_protocol(spec: Any) -> dict[str, Any]:
    """Valida el contrato y devuelve los valores junto a los derivados."""
    if not isinstance(spec, dict):
        raise ValueError("protocol.json debe contener un objeto JSON.")

    keys = set(spec)
    missing = sorted(REQUIRED_KEYS - keys)
    if missing:
        raise ValueError(f"Faltan claves en protocol.json: {', '.join(missing)}.")
    unknown = sorted(keys - REQUIRED_KEYS)
    if unknown:
        raise ValueError(f"Claves desconocidas en protocol.json: {', '.join(unknown)}.")

    values: dict[str, Any] = {
        key: _require_positive_int(spec, key) for key in sorted(INT_KEYS)
    }

    if values["port"] > 65535:
        raise ValueError("`port` debe estar entre 1 y 65535.")
    if values["bits_per_sample"] % 8 != 0:
        raise ValueError("`bits_per_sample` debe ser múltiplo de 8.")

    total_samples_scaled = values["sample_rate"] * values["packet_duration_ms"]
    if total_samples_scaled % 1000 != 0:
        raise ValueError(
            "`sample_rate * packet_duration_ms` debe ser divisible entre 1000 "
            "para obtener un número entero de muestras por paquete."
        )

    for key in PACKET_KEYS:
        packet = spec[key]
        if not isinstance(packet, str) or not packet:
            raise ValueError(f"`{key}` debe ser una cadena ASCII no vacía.")
        try:
            packet.encode("ascii")
        except UnicodeEncodeError as error:
            raise ValueError(f"`{key}` debe contener solo caracteres ASCII.") from error
        values[key] = packet

    values["sample_width_bytes"] = values["bits_per_sample"] // 8
    values["bytes_per_packet"] = (
        values["sample_rate"]
        * values["packet_duration_ms"]
        // 1000
        * values["channels"]
        * values["sample_width_bytes"]
    )
    return values


def _read_protocol(path: Path = PROTOCOL_JSON) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def load_protocol(path: Path = PROTOCOL_JSON) -> dict[str, Any]:
    return validate_protocol(_read_protocol(path))


def _channel_label(channels: int) -> str:
    return "mono" if channels == 1 else f"{channels} canales"


def render_python(spec: dict[str, Any]) -> str:
    values = validate_protocol(spec)
    channels = _channel_label(values["channels"])
    ping = "b" + json.dumps(values["ping_packet"])
    pong = "b" + json.dumps(values["pong_packet"])
    audio_format = (
        f"# Formato del audio: PCM de {values['bits_per_sample']} bits con signo, "
        f"{channels}, {values['sample_rate']} Hz, sin cabecera."
    )
    packet_comment = (
        f"# Cada datagrama UDP transporta {values['packet_duration_ms']} ms de audio "
        f"({values['bytes_per_packet']} bytes)."
    )
    return (
        "# Archivo generado automáticamente desde protocol.json.\n"
        "# No lo edites a mano: cambia protocol.json y ejecuta:\n"
        "#   python tools/generate_protocol.py\n"
        '"""Constantes del protocolo compartido con el emisor.\n'
        "\n"
        "Generado desde `protocol.json`; no editar a mano.\n"
        '"""\n'
        "\n"
        "from __future__ import annotations\n"
        "\n"
        f"{audio_format}\n"
        f"SAMPLE_RATE = {values['sample_rate']}\n"
        f"CHANNELS = {values['channels']}\n"
        f"BITS_PER_SAMPLE = {values['bits_per_sample']}\n"
        f"SAMPLE_WIDTH_BYTES = {values['sample_width_bytes']}\n"
        "\n"
        f"{packet_comment}\n"
        f"PACKET_DURATION_MS = {values['packet_duration_ms']}\n"
        f"BYTES_PER_PACKET = {values['bytes_per_packet']}\n"
        "\n"
        "# Puerto UDP fijo del receptor, para el sondeo y el audio.\n"
        f"DEFAULT_PORT = {values['port']}\n"
        "\n"
        "# Sondeo de disponibilidad del emisor y su respuesta.\n"
        f"PING_PACKET = {ping}\n"
        f"PONG_PACKET = {pong}\n"
        "\n"
        "# El emisor repite el sondeo mientras transmite para detectar la pérdida de\n"
        "# conexión. El receptor ya responde `PONG_PACKET`, así que solo se documentan.\n"
        f"HEARTBEAT_INTERVAL_MS = {values['heartbeat_interval_ms']}\n"
        f"HEARTBEAT_TIMEOUT_MS = {values['heartbeat_timeout_ms']}\n"
    )


def _dart_bytes(packet: str) -> str:
    return ", ".join(f"0x{byte:02X}" for byte in packet.encode("ascii"))


def render_dart(spec: dict[str, Any]) -> str:
    values = validate_protocol(spec)
    channels = _channel_label(values["channels"]).capitalize()
    ping_comment = f'  /// Sondeo de disponibilidad: "{values["ping_packet"]}".'
    pong_comment = (
        f'  /// Respuesta esperada del receptor: "{values["pong_packet"]}".'
    )
    return (
        "// Archivo generado automáticamente desde protocol.json.\n"
        "// No lo edites a mano: cambia protocol.json y ejecuta:\n"
        "//   python tools/generate_protocol.py\n"
        "\n"
        "/// Parámetros compartidos entre el emisor y el receptor.\n"
        "///\n"
        "/// El audio viaja como PCM sin cabecera: cada datagrama UDP contiene\n"
        f"/// exactamente [bytesPerPacket] bytes de muestras de {values['bits_per_sample']} bits.\n"
        "abstract final class AudioProtocol {\n"
        "  /// Frecuencia de muestreo acordada con el receptor.\n"
        f"  static const int sampleRate = {values['sample_rate']};\n"
        "\n"
        f"  /// {channels}.\n"
        f"  static const int channels = {values['channels']};\n"
        "\n"
        f"  /// Profundidad de muestra: PCM de {values['bits_per_sample']} bits con signo.\n"
        f"  static const int bitsPerSample = {values['bits_per_sample']};\n"
        "\n"
        "  /// Duración de audio que transporta cada paquete UDP.\n"
        f"  static const int packetDurationMs = {values['packet_duration_ms']};\n"
        "\n"
        "  static const int bytesPerSample = bitsPerSample ~/ 8;\n"
        "\n"
        f"  /// Bytes de audio por paquete ({values['bytes_per_packet']}).\n"
        "  static const int bytesPerPacket =\n"
        "      sampleRate * packetDurationMs ~/ 1000 * channels * bytesPerSample;\n"
        "\n"
        "  /// Puerto UDP fijo del receptor, para el sondeo y el audio.\n"
        f"  static const int receiverPort = {values['port']};\n"
        "\n"
        f"{ping_comment}\n"
        "  static const List<int> pingPacket = [\n"
        f"    {_dart_bytes(values['ping_packet'])},\n"
        "  ];\n"
        "\n"
        f"{pong_comment}\n"
        "  static const List<int> pongPacket = [\n"
        f"    {_dart_bytes(values['pong_packet'])},\n"
        "  ];\n"
        "\n"
        "  /// Cada cuánto comprueba el emisor que el receptor sigue vivo mientras\n"
        "  /// transmite. Usa el mismo `CSPKPING`/`CSPKPONG` del descubrimiento.\n"
        f"  static const int heartbeatIntervalMs = {values['heartbeat_interval_ms']};\n"
        "\n"
        "  /// Tiempo sin recibir `CSPKPONG` tras el cual se da la conexión por perdida.\n"
        f"  static const int heartbeatTimeoutMs = {values['heartbeat_timeout_ms']};\n"
        "}\n"
    )


def generated_outputs(root: Path = ROOT) -> dict[Path, str]:
    raw = _read_protocol(root / "protocol.json")
    return {
        root / "receptor" / "protocol.py": render_python(raw),
        root / "mobile_emisor" / "lib" / "audio" / "audio_protocol.dart": render_dart(
            raw
        ),
    }


def generate(root: Path = ROOT) -> list[Path]:
    written: list[Path] = []
    for path, content in generated_outputs(root).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def stale_outputs(root: Path = ROOT) -> list[Path]:
    stale: list[Path] = []
    for path, expected in generated_outputs(root).items():
        try:
            current = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            stale.append(path)
            continue
        if current != expected:
            stale.append(path)
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="No escribe archivos; falla si alguno no coincide con protocol.json.",
    )
    args = parser.parse_args(argv)

    try:
        if args.check:
            stale = stale_outputs()
            if stale:
                for path in stale:
                    print(
                        f"Desactualizado: {path.relative_to(ROOT)}",
                        file=sys.stderr,
                    )
                print(
                    "Ejecuta `python tools/generate_protocol.py` y commitea los cambios.",
                    file=sys.stderr,
                )
                return 1
            print("Los archivos de protocolo están al día.")
            return 0
        written = generate()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Error al generar el protocolo: {error}", file=sys.stderr)
        return 1

    for path in written:
        print(f"Generado: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

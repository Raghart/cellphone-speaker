"""Pruebas del generador de protocolo y de los archivos generados."""

from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
ROOT = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))

import generate_protocol  # noqa: E402


def load_generated_python():
    path = ROOT / "receptor" / "protocol.py"
    spec = importlib.util.spec_from_file_location("generated_protocol", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ProtocolContractTest(unittest.TestCase):
    def test_json_contract_values(self) -> None:
        values = generate_protocol.load_protocol()

        self.assertEqual(values["sample_rate"], 48000)
        self.assertEqual(values["channels"], 1)
        self.assertEqual(values["bits_per_sample"], 16)
        self.assertEqual(values["packet_duration_ms"], 20)
        self.assertEqual(values["bytes_per_packet"], 1920)
        self.assertEqual(values["port"], 5005)
        self.assertEqual(values["ping_packet"], "CSPKPING")
        self.assertEqual(values["pong_packet"], "CSPKPONG")
        self.assertEqual(values["heartbeat_interval_ms"], 1000)
        self.assertEqual(values["heartbeat_timeout_ms"], 3000)

    def test_generated_files_are_up_to_date(self) -> None:
        stale = generate_protocol.stale_outputs()

        self.assertEqual(
            stale,
            [],
            "Ejecuta `python tools/generate_protocol.py` para regenerarlos.",
        )

    def test_generated_python_exposes_all_constants(self) -> None:
        values = generate_protocol.load_protocol()
        protocol = load_generated_python()

        self.assertEqual(protocol.SAMPLE_RATE, values["sample_rate"])
        self.assertEqual(protocol.CHANNELS, values["channels"])
        self.assertEqual(protocol.BITS_PER_SAMPLE, values["bits_per_sample"])
        self.assertEqual(protocol.SAMPLE_WIDTH_BYTES, values["sample_width_bytes"])
        self.assertEqual(protocol.PACKET_DURATION_MS, values["packet_duration_ms"])
        self.assertEqual(protocol.BYTES_PER_PACKET, values["bytes_per_packet"])
        self.assertEqual(protocol.DEFAULT_PORT, values["port"])
        self.assertEqual(protocol.PING_PACKET, values["ping_packet"].encode("ascii"))
        self.assertEqual(protocol.PONG_PACKET, values["pong_packet"].encode("ascii"))
        self.assertEqual(
            protocol.HEARTBEAT_INTERVAL_MS, values["heartbeat_interval_ms"]
        )
        self.assertEqual(protocol.HEARTBEAT_TIMEOUT_MS, values["heartbeat_timeout_ms"])

    def test_validate_rejects_invalid_contracts(self) -> None:
        valid = generate_protocol.load_protocol()
        raw = {
            key: valid[key]
            for key in generate_protocol.REQUIRED_KEYS
        }

        cases = [
            ({**raw, "port": 0}, "port"),
            ({**raw, "port": 65536}, "port"),
            ({**raw, "bits_per_sample": 12}, "bits_per_sample"),
            (
                {**raw, "sample_rate": 44100, "packet_duration_ms": 5},
                "divisible",
            ),
            ({**raw, "ping_packet": ""}, "ping_packet"),
            ({**raw, "ping_packet": "PINGÑ"}, "ASCII"),
            ({key: value for key, value in raw.items() if key != "channels"}, "Faltan"),
            ({**raw, "extra": 1}, "desconocidas"),
        ]

        for spec, expected_message in cases:
            with self.subTest(expected=expected_message):
                with self.assertRaisesRegex(ValueError, expected_message):
                    generate_protocol.validate_protocol(spec)

    def test_check_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(ROOT / "protocol.json", root / "protocol.json")
            generate_protocol.generate(root)

            self.assertEqual(generate_protocol.stale_outputs(root), [])

            dart_path = root / "mobile_emisor" / "lib" / "audio" / "audio_protocol.dart"
            dart_path.write_text("// editado a mano\n", encoding="utf-8")

            self.assertEqual(generate_protocol.stale_outputs(root), [dart_path])

    def test_generation_is_deterministic(self) -> None:
        first = generate_protocol.generated_outputs()
        second = generate_protocol.generated_outputs()

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()

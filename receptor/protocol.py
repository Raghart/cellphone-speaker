# Archivo generado automáticamente desde protocol.json.
# No lo edites a mano: cambia protocol.json y ejecuta:
#   python tools/generate_protocol.py
"""Constantes del protocolo compartido con el emisor.

Generado desde `protocol.json`; no editar a mano.
"""

from __future__ import annotations

# Formato del audio: PCM de 16 bits con signo, mono, 48000 Hz, sin cabecera.
SAMPLE_RATE = 48000
CHANNELS = 1
BITS_PER_SAMPLE = 16
SAMPLE_WIDTH_BYTES = 2

# Cada datagrama UDP transporta 20 ms de audio (1920 bytes).
PACKET_DURATION_MS = 20
BYTES_PER_PACKET = 1920

# Puerto UDP fijo del receptor, para el sondeo y el audio.
DEFAULT_PORT = 5005

# Sondeo de disponibilidad del emisor y su respuesta.
PING_PACKET = b"CSPKPING"
PONG_PACKET = b"CSPKPONG"

# El emisor repite el sondeo mientras transmite para detectar la pérdida de
# conexión. El receptor ya responde `PONG_PACKET`, así que solo se documentan.
HEARTBEAT_INTERVAL_MS = 1000
HEARTBEAT_TIMEOUT_MS = 3000

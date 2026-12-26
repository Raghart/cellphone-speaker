// Archivo generado automáticamente desde protocol.json.
// No lo edites a mano: cambia protocol.json y ejecuta:
//   python tools/generate_protocol.py

/// Parámetros compartidos entre el emisor y el receptor.
///
/// El audio viaja como PCM sin cabecera: cada datagrama UDP contiene
/// exactamente [bytesPerPacket] bytes de muestras de 16 bits.
abstract final class AudioProtocol {
  /// Frecuencia de muestreo acordada con el receptor.
  static const int sampleRate = 48000;

  /// Mono.
  static const int channels = 1;

  /// Profundidad de muestra: PCM de 16 bits con signo.
  static const int bitsPerSample = 16;

  /// Duración de audio que transporta cada paquete UDP.
  static const int packetDurationMs = 20;

  static const int bytesPerSample = bitsPerSample ~/ 8;

  /// Bytes de audio por paquete (1920).
  static const int bytesPerPacket =
      sampleRate * packetDurationMs ~/ 1000 * channels * bytesPerSample;

  /// Puerto UDP fijo del receptor, para el sondeo y el audio.
  static const int receiverPort = 5005;

  /// Sondeo de disponibilidad: "CSPKPING".
  static const List<int> pingPacket = [
    0x43, 0x53, 0x50, 0x4B, 0x50, 0x49, 0x4E, 0x47,
  ];

  /// Respuesta esperada del receptor: "CSPKPONG".
  static const List<int> pongPacket = [
    0x43, 0x53, 0x50, 0x4B, 0x50, 0x4F, 0x4E, 0x47,
  ];

  /// Cada cuánto comprueba el emisor que el receptor sigue vivo mientras
  /// transmite. Usa el mismo `CSPKPING`/`CSPKPONG` del descubrimiento.
  static const int heartbeatIntervalMs = 1000;

  /// Tiempo sin recibir `CSPKPONG` tras el cual se da la conexión por perdida.
  static const int heartbeatTimeoutMs = 3000;
}

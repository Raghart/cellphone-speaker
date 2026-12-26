import 'package:app_movil/audio/audio_protocol.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('AudioProtocol', () {
    test('expone el contrato compartido con el receptor', () {
      expect(AudioProtocol.sampleRate, 48000);
      expect(AudioProtocol.channels, 1);
      expect(AudioProtocol.bitsPerSample, 16);
      expect(AudioProtocol.bytesPerSample, 2);
      expect(AudioProtocol.packetDurationMs, 20);
      expect(AudioProtocol.bytesPerPacket, 1920);
      expect(AudioProtocol.receiverPort, 5005);
      expect(AudioProtocol.heartbeatIntervalMs, 1000);
      expect(AudioProtocol.heartbeatTimeoutMs, 3000);
    });

    test('los paquetes de sondeo coinciden con CSPKPING y CSPKPONG', () {
      expect(
        AudioProtocol.pingPacket,
        'CSPKPING'.codeUnits,
      );
      expect(
        AudioProtocol.pongPacket,
        'CSPKPONG'.codeUnits,
      );
    });

    test('bytesPerPacket deriva del formato configurado', () {
      final expected =
          AudioProtocol.sampleRate *
          AudioProtocol.packetDurationMs ~/
          1000 *
          AudioProtocol.channels *
          AudioProtocol.bytesPerSample;

      expect(AudioProtocol.bytesPerPacket, expected);
    });
  });
}

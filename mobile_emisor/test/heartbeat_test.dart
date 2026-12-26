import 'dart:io';
import 'dart:typed_data';

import 'package:app_movil/audio/audio_protocol.dart';
import 'package:app_movil/audio/heartbeat.dart';
import 'package:app_movil/audio/link_metrics.dart';
import 'package:flutter_test/flutter_test.dart';

final InternetAddress _receiverAddress = InternetAddress('192.168.1.50');
const int _receiverPort = 5005;
final Uint8List _pongPacket = Uint8List.fromList(AudioProtocol.pongPacket);

HeartbeatMonitor _startedMonitor({int timeoutMs = 3000}) {
  return HeartbeatMonitor(timeoutMs: timeoutMs)..start(
    nowMs: 0,
    receiverAddress: _receiverAddress,
    receiverPort: _receiverPort,
  );
}

bool _sendPong(
  HeartbeatMonitor monitor,
  int nowMs, {
  Uint8List? data,
  InternetAddress? address,
  int? port,
}) {
  return monitor.handleDatagram(
    data: data ?? _pongPacket,
    address: address ?? _receiverAddress,
    port: port ?? _receiverPort,
    nowMs: nowMs,
  );
}

void main() {
  group('HeartbeatMonitor', () {
    test('usa por defecto la cadencia y el timeout del protocolo', () {
      final monitor = HeartbeatMonitor();

      expect(monitor.intervalMs, AudioProtocol.heartbeatIntervalMs);
      expect(monitor.timeoutMs, AudioProtocol.heartbeatTimeoutMs);
      expect(monitor.isActive, isFalse);
      expect(monitor.hasConnectionLost, isFalse);
    });

    test('inactivo no envía pings ni acepta pongs', () {
      final monitor = HeartbeatMonitor();

      expect(monitor.onTick(0), HeartbeatTickAction.none);
      expect(_sendPong(monitor, 100), isFalse);
      expect(monitor.metrics.latencyMs, isNull);
    });

    test('pide un ping en cada tick antes del timeout', () {
      final monitor = _startedMonitor();

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(2000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(2999), HeartbeatTickAction.sendPing);
      expect(monitor.isActive, isTrue);
      expect(monitor.hasConnectionLost, isFalse);
    });

    test('declara la conexión perdida al agotarse el timeout una sola vez', () {
      final monitor = _startedMonitor();

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(3000), HeartbeatTickAction.connectionLost);
      expect(monitor.hasConnectionLost, isTrue);
      expect(monitor.onTick(4000), HeartbeatTickAction.none);
      expect(monitor.onTick(10000), HeartbeatTickAction.none);
    });

    test('respeta un timeout distinto al del protocolo', () {
      final monitor = _startedMonitor(timeoutMs: 500);

      expect(monitor.onTick(499), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(500), HeartbeatTickAction.connectionLost);
    });

    test('un pong del receptor reinicia el timeout', () {
      final monitor = _startedMonitor();

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      expect(_sendPong(monitor, 1500), isTrue);
      expect(monitor.onTick(3000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(4499), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(4500), HeartbeatTickAction.connectionLost);
    });

    test('un pong sin ping pendiente también reinicia el timeout', () {
      final monitor = _startedMonitor();

      expect(_sendPong(monitor, 500), isTrue);
      expect(monitor.onTick(3000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(3499), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(3500), HeartbeatTickAction.connectionLost);
    });

    test('rechaza un pong con un paquete desconocido', () {
      final monitor = _startedMonitor();

      final wrongPacket = Uint8List.fromList(AudioProtocol.pongPacket)
        ..[AudioProtocol.pongPacket.length - 1] = 0x41;
      expect(_sendPong(monitor, 1000, data: wrongPacket), isFalse);
      expect(
        _sendPong(
          monitor,
          1000,
          data: Uint8List.fromList(AudioProtocol.pingPacket),
        ),
        isFalse,
      );
      expect(
        _sendPong(monitor, 1000, data: Uint8List.fromList([1, 2, 3])),
        isFalse,
      );
      expect(monitor.onTick(3000), HeartbeatTickAction.connectionLost);
    });

    test('rechaza un pong que no viene del receptor destino', () {
      final monitor = _startedMonitor();

      expect(
        _sendPong(monitor, 1000, address: InternetAddress('192.168.1.51')),
        isFalse,
      );
      expect(_sendPong(monitor, 1000, port: 5006), isFalse);
      expect(monitor.onTick(3000), HeartbeatTickAction.connectionLost);
    });

    test('actualiza las métricas con los pings enviados y los pongs', () {
      final monitor = _startedMonitor();

      expect(monitor.metrics.latencyMs, isNull);
      expect(monitor.metrics.lossPercent, 0);
      expect(monitor.metrics.quality, LinkQuality.good);

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      final afterPing = monitor.onPingSent(1000);
      expect(afterPing.latencyMs, isNull);
      expect(afterPing.lossPercent, 0);

      expect(_sendPong(monitor, 1040), isTrue);
      expect(monitor.metrics.latencyMs, 20);
      expect(monitor.metrics.lossPercent, 0);
      expect(monitor.metrics.quality, LinkQuality.good);

      expect(monitor.onTick(2000), HeartbeatTickAction.sendPing);
      monitor.onPingSent(2000);
      expect(monitor.metrics.lossPercent, 0);

      expect(monitor.onTick(3000), HeartbeatTickAction.sendPing);
      monitor.onPingSent(3000);
      expect(monitor.metrics.lossPercent, 50);
      expect(monitor.metrics.quality, LinkQuality.poor);
    });

    test('marca la conexión perdida por un fallo de envío una sola vez', () {
      final monitor = _startedMonitor();

      expect(monitor.markConnectionLost(), isTrue);
      expect(monitor.hasConnectionLost, isTrue);
      expect(monitor.markConnectionLost(), isFalse);
      expect(monitor.onTick(1000), HeartbeatTickAction.none);
      expect(monitor.onTick(3000), HeartbeatTickAction.none);
    });

    test('stop desactiva el latido y limpia el estado de la sesión', () {
      final monitor = _startedMonitor();

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      monitor.onPingSent(1000);
      expect(_sendPong(monitor, 1040), isTrue);
      expect(monitor.metrics.latencyMs, 20);

      monitor.stop();

      expect(monitor.isActive, isFalse);
      expect(monitor.hasConnectionLost, isFalse);
      expect(monitor.metrics.latencyMs, isNull);
      expect(monitor.metrics.lossPercent, 0);
      expect(monitor.onTick(1000), HeartbeatTickAction.none);
      expect(_sendPong(monitor, 1000), isFalse);
      expect(monitor.markConnectionLost(), isFalse);
    });

    test('start reinicia el timeout, la pérdida y las métricas', () {
      final monitor = _startedMonitor();

      expect(monitor.onTick(1000), HeartbeatTickAction.sendPing);
      monitor.onPingSent(1000);
      expect(_sendPong(monitor, 1040), isTrue);
      expect(monitor.markConnectionLost(), isTrue);

      monitor.start(
        nowMs: 5000,
        receiverAddress: _receiverAddress,
        receiverPort: _receiverPort,
      );

      expect(monitor.isActive, isTrue);
      expect(monitor.hasConnectionLost, isFalse);
      expect(monitor.metrics.latencyMs, isNull);
      expect(monitor.metrics.lossPercent, 0);
      expect(monitor.onTick(5000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(7000), HeartbeatTickAction.sendPing);
      expect(monitor.onTick(8000), HeartbeatTickAction.connectionLost);
    });
  });
}

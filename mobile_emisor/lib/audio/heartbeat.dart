import 'dart:io';
import 'dart:typed_data';

import 'audio_protocol.dart';
import 'link_metrics.dart';

/// Acción que corresponde ejecutar al procesar un tick del latido.
enum HeartbeatTickAction {
  none,
  sendPing,
  connectionLost,
}

/// Lógica del latido del emisor: espera de `CSPKPONG`, timeout y métricas del
/// enlace.
class HeartbeatMonitor {
  HeartbeatMonitor({
    this.intervalMs = AudioProtocol.heartbeatIntervalMs,
    this.timeoutMs = AudioProtocol.heartbeatTimeoutMs,
  }) : assert(intervalMs > 0),
       assert(timeoutMs > 0);

  /// Cada cuánto se debe pedir un ping al monitor.
  final int intervalMs;

  /// Tiempo máximo sin pong antes de dar la conexión por perdida.
  final int timeoutMs;

  final LinkMetricsTracker _metricsTracker = LinkMetricsTracker();

  int _lastPongAtMs = 0;
  bool _active = false;
  bool _connectionLost = false;
  String? _receiverAddress;
  int? _receiverPort;

  bool get isActive => _active;

  /// True desde que se agota el timeout o falla el envío hasta [start] de una nueva sesión o [stop].
  bool get hasConnectionLost => _connectionLost;

  /// Métricas acumuladas de la sesión actual.
  AudioLinkMetrics get metrics => _metricsTracker.metrics;

  /// Arranca una sesión de latido en [nowMs].
  void start({
    required int nowMs,
    required InternetAddress receiverAddress,
    required int receiverPort,
  }) {
    _active = true;
    _connectionLost = false;
    _lastPongAtMs = nowMs;
    _receiverAddress = receiverAddress.address;
    _receiverPort = receiverPort;
    _metricsTracker.reset();
  }

  /// Detiene el latido y descarta el estado de la sesión.
  void stop() {
    _active = false;
    _connectionLost = false;
    _lastPongAtMs = 0;
    _receiverAddress = null;
    _receiverPort = null;
    _metricsTracker.reset();
  }

  /// Decide qué hacer en el tick correspondiente a [nowMs].
  HeartbeatTickAction onTick(int nowMs) {
    if (!_active || _connectionLost) {
      return HeartbeatTickAction.none;
    }
    if (nowMs - _lastPongAtMs >= timeoutMs) {
      _connectionLost = true;
      return HeartbeatTickAction.connectionLost;
    }
    return HeartbeatTickAction.sendPing;
  }

  /// Registra que el ping del tick se envió en [nowMs] y devuelve las métricas.
  AudioLinkMetrics onPingSent(int nowMs) {
    _metricsTracker.onPingSent(nowMs);
    return _metricsTracker.metrics;
  }

  /// Procesa un datagrama recibido y devuelve si era un `CSPKPONG` válido del receptor destino.
  bool handleDatagram({
    required Uint8List data,
    required InternetAddress address,
    required int port,
    required int nowMs,
  }) {
    if (!_active) {
      return false;
    }
    if (!isPongPacket(data) ||
        address.address != _receiverAddress ||
        port != _receiverPort) {
      return false;
    }
    _lastPongAtMs = nowMs;
    _metricsTracker.onPongReceived(nowMs);
    return true;
  }

  /// Marca la conexión como perdida por un fallo de envío o del socket.
  bool markConnectionLost() {
    if (!_active || _connectionLost) {
      return false;
    }
    _connectionLost = true;
    return true;
  }
}

/// Indica si [data] es exactamente el datagrama `CSPKPONG` del receptor.
bool isPongPacket(Uint8List data) {
  const expected = AudioProtocol.pongPacket;
  if (data.length != expected.length) {
    return false;
  }
  for (var i = 0; i < expected.length; i++) {
    if (data[i] != expected[i]) {
      return false;
    }
  }
  return true;
}

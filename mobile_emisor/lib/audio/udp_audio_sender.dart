import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:record/record.dart';

import 'audio_error.dart';
import 'audio_level.dart';
import 'audio_protocol.dart';
import 'heartbeat.dart';
import 'link_metrics.dart';
import 'pcm_packetizer.dart';

export 'audio_error.dart';

/// Receptor descubierto en la red local.
class DiscoveredReceiver {
  const DiscoveredReceiver({required this.address, required this.port});

  final InternetAddress address;
  final int port;

  String get label => '${address.address}:$port';
}

const String _broadcastAddress = '255.255.255.255';

Future<DiscoveredReceiver?> discoverReceiver({
  int port = AudioProtocol.receiverPort,
  Duration timeout = const Duration(seconds: 5),
}) async {
  if (!_isValidPort(port)) {
    return null;
  }

  RawDatagramSocket? socket;
  StreamSubscription<RawSocketEvent>? subscription;

  try {
    socket = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
    final activeSocket = socket;
    activeSocket.broadcastEnabled = true;

    final response = Completer<DiscoveredReceiver?>();
    subscription = activeSocket.listen(
      (event) {
        if (event != RawSocketEvent.read) {
          return;
        }
        final datagram = activeSocket.receive();
        if (datagram != null && isPongPacket(datagram.data)) {
          if (!response.isCompleted) {
            response.complete(
              DiscoveredReceiver(
                address: datagram.address,
                port: datagram.port,
              ),
            );
          }
        }
      },
      onError: (Object _) {
        // Un error del socket durante el sondeo equivale a no encontrar
        // receptor; el controlador decidirá qué mostrar al usuario.
        if (!response.isCompleted) {
          response.complete(null);
        }
      },
    );

    final broadcast = InternetAddress(_broadcastAddress);
    // Se repite el sondeo durante toda la espera por si se pierde algún
    // datagrama UDP o el receptor tarda en arrancar.
    void sendPing() {
      if (response.isCompleted) {
        return;
      }
      try {
        activeSocket.send(AudioProtocol.pingPacket, broadcast, port);
      } on SocketException {
        if (!response.isCompleted) {
          response.complete(null);
        }
      }
    }

    sendPing();
    final pingTimer = Timer.periodic(
      const Duration(seconds: 1),
      (_) => sendPing(),
    );
    try {
      return await response.future.timeout(timeout, onTimeout: () => null);
    } finally {
      pingTimer.cancel();
    }
  } on SocketException {
    return null;
  } finally {
    await subscription?.cancel();
    socket?.close();
  }
}

/// Captura el micrófono y transmite el audio por UDP al receptor.
/// Mientras transmite comprueba con `CSPKPING`/`CSPKPONG` que el receptor
/// sigue vivo; si deja de responder publica [connectionLost] una sola vez.
/// Los errores del micrófono se publican en [errors].
class AudioUdpSender {
  final AudioRecorder _recorder = AudioRecorder();
  final StreamController<AudioSenderException> _errors =
      StreamController<AudioSenderException>.broadcast();
  final StreamController<void> _connectionLost =
      StreamController<void>.broadcast();
  final StreamController<AudioLinkMetrics> _linkMetrics =
      StreamController<AudioLinkMetrics>.broadcast();
  final StreamController<double> _audioLevel =
      StreamController<double>.broadcast();
  final AudioLevelMeter _levelMeter = AudioLevelMeter();
  final Stopwatch _clock = Stopwatch();
  final HeartbeatMonitor _heartbeat = HeartbeatMonitor();

  RawDatagramSocket? _socket;
  InternetAddress? _receiverAddress;
  int? _receiverPort;
  PcmPacketizer? _packetizer;
  StreamSubscription<Uint8List>? _audioSubscription;
  StreamSubscription<RawSocketEvent>? _socketSubscription;
  Timer? _heartbeatTimer;
  bool _isStreaming = false;
  bool _disposed = false;

  bool get isStreaming => _isStreaming;

  /// Errores asíncronos de captura o de envío, ya categorizados.
  Stream<AudioSenderException> get errors => _errors.stream;

  /// Se emite una vez cuando el receptor deja de responder al sondeo periódico
  /// o el socket deja de poder enviar. El controlador decide cómo recuperarse.
  Stream<void> get connectionLost => _connectionLost.stream;

  /// Métricas del enlace calculadas con el latido. Se emiten al enviar cada
  /// ping y al recibir cada pong; al arrancar se publica el estado vacío.
  Stream<AudioLinkMetrics> get linkMetrics => _linkMetrics.stream;

  /// Nivel de volumen (0..1) del audio capturado, ya suavizado para pintarlo.
  /// Se calcula antes de enviar cada trozo por UDP.
  Stream<double> get audioLevel => _audioLevel.stream;

  /// Pide permiso, abre el socket UDP y empieza a enviar audio del micrófono.
  Future<void> start({
    required InternetAddress receiverAddress,
    required int port,
  }) async {
    if (_disposed) {
      throw const AudioSenderException(AudioSenderErrorKind.disposed);
    }
    if (_isStreaming) {
      throw const AudioSenderException(AudioSenderErrorKind.alreadyStreaming);
    }
    if (!_isValidPort(port)) {
      throw const AudioSenderException(AudioSenderErrorKind.invalidPort);
    }

    bool hasPermission;
    try {
      hasPermission = await _recorder.hasPermission();
    } on Exception catch (error) {
      throw AudioSenderException(
        AudioSenderErrorKind.microphoneUnavailable,
        cause: error,
      );
    }
    if (!hasPermission) {
      throw const AudioSenderException(AudioSenderErrorKind.permissionDenied);
    }

    final RawDatagramSocket socket;
    try {
      socket = await RawDatagramSocket.bind(
        _bindAddressFor(receiverAddress),
        0,
      );
    } on SocketException catch (error) {
      throw AudioSenderException(AudioSenderErrorKind.network, cause: error);
    }

    try {
      final stream = await _recorder.startStream(
        const RecordConfig(
          encoder: AudioEncoder.pcm16bits,
          sampleRate: AudioProtocol.sampleRate,
          numChannels: AudioProtocol.channels,
        ),
      );

      _socket = socket;
      _receiverAddress = receiverAddress;
      _receiverPort = port;
      _packetizer = PcmPacketizer(AudioProtocol.bytesPerPacket);
      _isStreaming = true;
      _clock
        ..reset()
        ..start();
      _heartbeat.start(
        nowMs: 0,
        receiverAddress: receiverAddress,
        receiverPort: port,
      );
      _levelMeter.reset();
      _linkMetrics.add(AudioLinkMetrics.empty);
      _audioLevel.add(0);
      _socketSubscription = socket.listen(
        _onSocketEvent,
        onError: (Object _) => _notifyConnectionLost(),
      );
      _heartbeatTimer = Timer.periodic(
        Duration(milliseconds: _heartbeat.intervalMs),
        (_) => _sendHeartbeat(),
      );
      _audioSubscription = stream.listen(
        _sendAudio,
        onError: (Object error, StackTrace stackTrace) {
          _errors.add(
            AudioSenderException(AudioSenderErrorKind.capture, cause: error),
          );
          unawaited(stop());
        },
        cancelOnError: true,
      );
    } on Exception catch (error) {
      socket.close();
      throw AudioSenderException(
        AudioSenderErrorKind.microphoneUnavailable,
        cause: error,
      );
    }
  }

  /// Detiene la captura, cierra el socket y descarta el audio incompleto.
  Future<void> stop() async {
    if (!_isStreaming) {
      return;
    }
    _isStreaming = false;

    _heartbeatTimer?.cancel();
    _heartbeatTimer = null;

    final socketSubscription = _socketSubscription;
    _socketSubscription = null;
    await socketSubscription?.cancel();

    final subscription = _audioSubscription;
    _audioSubscription = null;
    await subscription?.cancel();

    try {
      await _recorder.stop();
    } on Exception catch (error) {
      _errors.add(
        AudioSenderException(AudioSenderErrorKind.capture, cause: error),
      );
    } finally {
      _socket?.close();
      _socket = null;
      _receiverAddress = null;
      _receiverPort = null;
      _packetizer?.reset();
      _packetizer = null;
      _clock
        ..stop()
        ..reset();
      _heartbeat.stop();
      _levelMeter.reset();
      if (!_audioLevel.isClosed) {
        _audioLevel.add(0);
      }
    }
  }

  /// Detiene la transmisión y libera el grabador.
  Future<void> dispose() async {
    if (_disposed) {
      return;
    }
    _disposed = true;
    await stop();
    await _recorder.dispose();
    await _errors.close();
    await _connectionLost.close();
    await _linkMetrics.close();
    await _audioLevel.close();
  }

  void _sendAudio(Uint8List chunk) {
    final socket = _socket;
    final address = _receiverAddress;
    final port = _receiverPort;
    final packetizer = _packetizer;
    if (socket == null ||
        address == null ||
        port == null ||
        packetizer == null ||
        _heartbeat.hasConnectionLost) {
      return;
    }

    // El nivel se calcula sobre el mismo PCM que se envía, antes de
    // empaquetarlo; así la pantalla refleja lo que el receptor va a recibir.
    if (!_audioLevel.isClosed) {
      _audioLevel.add(_levelMeter.addPcm16(chunk));
    }

    for (final packet in packetizer.add(chunk)) {
      try {
        socket.send(packet, address, port);
      } on SocketException {
        // Que el socket no pueda enviar suele significar que la red se cayó.
        // El controlador se encarga de reintentar la conexión.
        _notifyConnectionLost();
        return;
      }
    }
  }

  void _onSocketEvent(RawSocketEvent event) {
    if (event != RawSocketEvent.read) {
      return;
    }
    final socket = _socket;
    if (socket == null) {
      return;
    }

    final nowMs = _clock.elapsedMilliseconds;
    Datagram? datagram;
    while ((datagram = socket.receive()) != null) {
      final response = datagram!;
      final accepted = _heartbeat.handleDatagram(
        data: response.data,
        address: response.address,
        port: response.port,
        nowMs: nowMs,
      );
      if (accepted) {
        _emitLinkMetrics();
      }
    }
  }

  void _sendHeartbeat() {
    if (!_isStreaming) {
      return;
    }
    final nowMs = _clock.elapsedMilliseconds;
    final action = _heartbeat.onTick(nowMs);
    if (action == HeartbeatTickAction.connectionLost) {
      _emitConnectionLost();
      return;
    }
    if (action != HeartbeatTickAction.sendPing) {
      return;
    }

    final socket = _socket;
    final address = _receiverAddress;
    final port = _receiverPort;
    if (socket == null || address == null || port == null) {
      return;
    }

    try {
      socket.send(AudioProtocol.pingPacket, address, port);
    } on SocketException {
      _notifyConnectionLost();
      return;
    }
    _heartbeat.onPingSent(nowMs);
    _emitLinkMetrics();
  }

  void _emitLinkMetrics() {
    if (!_linkMetrics.isClosed) {
      _linkMetrics.add(_heartbeat.metrics);
    }
  }

  void _notifyConnectionLost() {
    if (_disposed) {
      return;
    }
    if (_heartbeat.markConnectionLost()) {
      _emitConnectionLost();
    }
  }

  void _emitConnectionLost() {
    if (_disposed || _connectionLost.isClosed) {
      return;
    }
    _connectionLost.add(null);
  }
}

InternetAddress _bindAddressFor(InternetAddress address) {
  return address.type == InternetAddressType.IPv6
      ? InternetAddress.anyIPv6
      : InternetAddress.anyIPv4;
}

bool _isValidPort(int port) => port >= 1 && port <= 65535;

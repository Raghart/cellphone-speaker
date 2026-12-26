# AGENTS.md — Emisor (Flutter/Android)

App Android en Flutter/Dart que captura el micrófono y envía PCM por UDP al receptor de Windows. Este archivo resume la estructura y las reglas técnicas para modificarla; el contrato compartido y el contexto general están en [`../AGENTS.md`](../AGENTS.md), [`../README.md`](../README.md) y [`../docs/architecture.md`](../docs/architecture.md). Uso, requisitos e instalación están en [`README.md`](README.md) y [`docs/development.md`](docs/development.md).

## Mapa de `lib/`

| Ruta | Responsabilidad |
| --- | --- |
| `main.dart` | Arranque de `EmisorApp` y aplicación de `EmisorTheme.dark`. Sin lógica de audio. |
| `audio/audio_protocol.dart` | Constantes del protocolo generadas desde `../protocol.json` (formato, bytes por paquete, puerto, `CSPKPING`/`CSPKPONG`, cadencia y timeout del latido); no editar a mano. |
| `audio/pcm_packetizer.dart` | `PcmPacketizer`: acumula trozos arbitrarios del micrófono y solo emite paquetes completos del tamaño fijo. |
| `audio/audio_level.dart` | `AudioLevelMeter`, `pcm16Level()` y `pcm16Rms()`: nivel RMS en dBFS suavizado (subida rápida, bajada lenta) para el visualizador. |
| `audio/link_metrics.dart` | `AudioLinkMetrics`, `LinkMetricsTracker` y `LinkQuality`: latencia de un sentido, pérdida y calidad a partir del latido. |
| `audio/heartbeat.dart` | `HeartbeatMonitor` e `isPongPacket()`: máquina de estados del latido (ping por tick, timeout, validación de remitente y `CSPKPONG`, aviso único de pérdida), sin sockets ni timers propios. |
| `audio/audio_error.dart` | `AudioSenderErrorKind` y `AudioSenderException`: categorías internas de error y detalle técnico en `cause` solo para diagnóstico. |
| `audio/udp_audio_sender.dart` | `discoverReceiver()` por broadcast y `AudioUdpSender`: captura, socket UDP, envío, latido, métricas y nivel de audio. |
| `background/foreground_task_service.dart` | `ForegroundTaskService`: inicializa `flutter_foreground_task`, pide permiso de notificaciones y arranca/actualiza/detiene la notificación permanente. |
| `background/streaming_task_handler.dart` | Punto de entrada del isolate del servicio (`startStreamingTask()`) y `StreamingTaskHandler` mínimo; no hace trabajo de audio ni tiene botones. |
| `ui/emisor_page.dart` | Observa al controlador y compone la pantalla (`EmisorAppBar`, `DiscoveryPanel` o `StreamingPanel`, aviso y `ConnectionAction`). Sin lógica de conexión. |
| `ui/emisor_controller.dart` | `EmisorController`: estado, acciones (`connect`, `toggleRecording`, `closeConnection`), manejo de errores, cronómetro de streaming, reconexión y limpieza. |
| `ui/emisor_error.dart` | `EmisorError` y `emisorErrorForSender()`: traducen errores internos a títulos y mensajes seguros en inglés. |
| `ui/emisor_state.dart` | `EmisorState`: `disconnected`, `searching`, `connected`, `streaming`, `reconnecting` y `error`. |
| `ui/streaming_time.dart` | `formatStreamingDuration()` (`m:ss` o `h:mm:ss`) y `formatStreamingNotification()` para la notificación. |
| `ui/widgets/` | Widgets de presentación: `EmisorAppBar`, `PanelFrame`, `DiscoveryPanel`, `WifiAnimation`, `StreamingPanel`, `AudioVisualizer` y `ConnectionAction`. |
| `theme/emisor_theme.dart` | Paleta `EmisorColors` (degradado de fondo, acentos azul/morado/rojo, superficies) y `EmisorTheme.dark`. |
| `theme/emisor_typography.dart` | Tipografía centralizada con tres familias de `google_fonts`: Space Grotesk (títulos), Barlow Condensed (cronómetro) y Manrope (texto de apoyo y controles). |
| `test/` | Tests unitarios de packetizer, protocolo, nivel de audio, métricas, heartbeat, tiempo y errores. |
| `analysis_options.yaml` | `flutter_lints` activado y exclusión de `build/**` y `android/**` del analizador. |

## Flujo de datos

1. `EmisorPage` delega en `EmisorController`. `connect()` llama a `discoverReceiver()`, que abre un `RawDatagramSocket` efímero con broadcast, envía `CSPKPING` a `255.255.255.255:5005` al instante y cada 1 s durante una espera máxima de 5 s. Devuelve la IP y el puerto del primer `CSPKPONG` válido, o `null` por timeout o `SocketException`. Sin receptor, el estado vuelve a `disconnected`, el mensaje de `EmisorError.receiverNotFound` queda marcado como error y la UI lo muestra en rojo.
2. Al grabar, `AudioUdpSender.start()` comprueba el permiso de micrófono, abre el socket UDP hacia el receptor descubierto y llama a `AudioRecorder.startStream` con PCM16 mono a 48 kHz. Publica `AudioLinkMetrics.empty` y nivel `0` al arrancar.
3. Cuando el envío arranca, `EmisorController` pasa a `streaming` y pide a `ForegroundTaskService.start()` el servicio en primer plano con tipo `microphone` y la notificación *Streaming to local receiver (m:ss).* Si Android deniega notificaciones o el servicio falla, guarda el aviso en `alertMessage` (la pantalla lo muestra en rojo sobre el botón) pero la transmisión continúa.
4. Cada trozo del stream calcula el nivel con `AudioLevelMeter` y lo publica en `AudioUdpSender.audioLevel` antes de empaquetarlo; `EmisorController` lo reexpone como `ValueListenable<double>` (`audioLevel`). El trozo entra en `PcmPacketizer` y solo los paquetes completos se envían por UDP; los bytes sobrantes esperan al siguiente trozo. El nivel solo alimenta la UI y no cambia el protocolo.
5. En paralelo, un `Timer.periodic` de 1 s llama a `HeartbeatMonitor.onTick()`. Si corresponde, `AudioUdpSender` envía `CSPKPING` por el mismo socket y pasa los datagramas recibidos a `HeartbeatMonitor.handleDatagram()`, que solo acepta `CSPKPONG` del receptor y puerto esperados. Los pings/pongs actualizan `LinkMetricsTracker` y publican `linkMetrics`; tras 3 s sin respuesta válida (o si falla el envío), el monitor marca la conexión perdida una sola vez y se emite `connectionLost`.
6. `EmisorController` reacciona a `connectionLost` pasando a `reconnecting`, pausando el cronómetro y deteniendo el envío. Cambia la notificación a *Connection lost. Reconnecting…* y reintenta `discoverReceiver()` con espera creciente de 1 s hasta 5 s. Al recuperar el receptor reinicia el envío, reanuda el cronómetro sin perder lo acumulado, vuelve a `streaming` y restaura el texto de la notificación.
7. `stop()` cancela latido, timers y suscripciones, detiene el grabador, cierra el socket, descarta el resto incompleto y emite nivel `0`. `dispose()` libera además el grabador. `closeConnection()` cancela una reconexión en curso, detiene envío y servicio, y deja estado `disconnected` sin receptor. La transmisión se detiene solo desde la app: la notificación no tiene botones.

## Invariantes y convenciones del emisor

- **Import de UI:** usa `package:material_ui/material_ui.dart` (dependencia `material_ui`), no `package:flutter/material.dart`. Mantén ese import para no romper la compilación.
- **Tema y estilo:** los colores viven solo en `theme/emisor_theme.dart` (tokens de `EmisorColors` o `ColorScheme` del tema) y la tipografía solo en `theme/emisor_typography.dart`. No introduzcas `Color(...)` sueltos, familias fuera de Space Grotesk/Barlow Condensed/Manrope ni `fontFamily` directos en widgets. La semántica de color es azul (`accentBlue`) para buscar, morado (`record`) para grabar y rojo (`danger`/`dangerSurface`) para cerrar conexión.
- **Idioma:** todo texto visible para el usuario (títulos, botones, mensajes, tooltips y estados) va en inglés. Comentarios y documentación pueden seguir en español.
- **Estados y UI:** sin receptor (`disconnected`, `searching`, `error`) se muestra `DiscoveryPanel` con `WifiAnimation` en bucle, el título y el mensaje/tip; la `EmisorAppBar` solo aparece cuando `hasReceiver` es true (`connected`, `streaming`, `reconnecting`). Con receptor se muestra `StreamingPanel` con el cronómetro grande, `AudioVisualizer` a todo el ancho y las métricas en cuadritos (guiones durante `connected` y `reconnecting` para no mostrar datos obsoletos). Ambos paneles usan `PanelFrame` (altura fija `PanelFrame.height` = 420, transparente, sin borde) y `EmisorPage` los cruza con un `AnimatedSwitcher`; el cuerpo del panel ocupa todo el ancho y el encabezado/pie conservan su margen interno. `isBusy` deshabilita acciones mientras hay operaciones asíncronas. En `reconnecting` el botón de grabar queda deshabilitado y **Close connection** sigue disponible para cancelar.
- **Visualizador de audio:** `AudioVisualizer` escucha el `ValueListenable` de nivel y dibuja la onda `siri_wave` con su propio `AnimationController`; no guarda historial. Solo se considera voz por encima del umbral con histéresis y solo se anima durante `streaming` con nivel suficiente; en `connected` y `reconnecting` queda como línea quieta. Al detener, cerrar, entrar en error o pasar a `reconnecting` el nivel vuelve a cero. Mientras se transmite el ticker sigue activo aunque no haya voz para responder al instante; al salir de `streaming` se detiene si no hay caída pendiente de animar.
- **Cronómetro:** lo lleva `EmisorController` con `Stopwatch` y un `Timer.periodic` de 1 s. Empieza en cero al iniciar el streaming, se pausa en `reconnecting` y se reanuda al recuperar el receptor. Stop, Close connection, error y `dispose()` lo reinician. El mismo ticker actualiza la notificación con `formatStreamingNotification()`, así ambos tiempos coinciden.
- **Métricas del enlace:** `LinkMetricsTracker` calcula latencia = RTT del latido / 2 (redondeado) y pérdida = porcentaje de pings resueltos sin respuesta; solo hay un ping pendiente a la vez y los pongs inválidos, duplicados o de otro remitente se ignoran. Umbrales de `LinkQuality`: Good con latencia ≤ 60 ms y pérdida < 2 %; Fair con latencia ≤ 150 ms y pérdida < 10 %; el resto Poor. Si cambias el cálculo actualiza `test/link_metrics_test.dart`; no agregues números de secuencia al audio sin cambiar ambos protocolos y el receptor.
- **Errores y avisos:** los errores posteriores a `start()` del micrófono se publican en `AudioUdpSender.errors` como `AudioSenderException`; `EmisorController` los traduce con `emisorErrorForSender()` y pasa a `error` conservando el receptor olvidado en la UI. Las caídas de red van por `connectionLost` a `reconnecting`, no a `error`. Lo visible al usuario vive solo en `ui/emisor_error.dart` (genérico y accionable); nunca interpoles excepciones, `toString()`, nombres de plugins, códigos ni detalles de socket en `statusMessage`, `alertMessage` ni en la notificación. El detalle técnico va solo a `debugPrint` o al `cause` de `AudioSenderException`. Al añadir una categoría, agrega su mapeo seguro y su test en `test/emisor_error_test.dart`. No uses snackbars: el error se lee en el panel en rojo y los avisos secundarios del servicio en `alertMessage`, que se limpia al detener, cerrar o entrar en `error`.
- **Limpieza y ciclo de vida:** `closeConnection()` y los fallos al detener la captura nunca deben dejar `isBusy` bloqueado ni pisar el estado que provocó el usuario; se registran con `debugPrint` y la UI queda utilizable. `EmisorController.dispose()` cancela todas las suscripciones (errores, conexión perdida, métricas, nivel), libera el sender y detiene el servicio; ignora los `await` que terminan después de `dispose()`. `EmisorPage` solo crea y libera el controlador.
- **Servicio en primer plano:** el audio y el socket permanecen en el isolate principal; `StreamingTaskHandler` solo mantiene el servicio vivo, sin canal de comunicación ni botones. No muevas la captura al `TaskHandler`: duplicaría el estado del envío. `stopWithTask` debe seguir en `false` (también en `AndroidManifest.xml`): Android pausa la Activity al bloquear la pantalla y el servicio se detendría si fuera `true`; con `false` la notificación y el servicio siguen activos hasta que el usuario detiene la transmisión desde la app.
- **Captura y protocolo:** `record` no garantiza el tamaño de los trozos. Todo chunk debe pasar por `PcmPacketizer` con `AudioProtocol.bytesPerPacket`, nunca enviarse directo. Las constantes del protocolo se editan solo en `../protocol.json` y se regeneran con `python tools/generate_protocol.py` desde la raíz; `audio_protocol.dart` no se edita a mano.
- **Dependencias de presentación:** `google_fonts`, `flutter_animate`, `phosphor_flutter`, `lucide_icons_flutter`, `flutter_svg`, `siri_wave`, `lottie` y `material_ui` son solo de UI y no deben contener lógica de conexión ni de audio. `google_fonts` descarga las fuentes la primera vez; si la app debe funcionar sin red, empaqueta los `.ttf` y declara la familia en `pubspec.yaml`. Justifica cualquier dependencia nueva y prefiere lo ya presente.
- **Splash nativo:** la configuración `flutter_native_splash` de `pubspec.yaml` usa `assets/logo/splash_logo.png` y el color `#0C0614` (`EmisorColors.background`). Si cambias esa configuración, regenera los recursos con `dart run flutter_native_splash:create`; no edites a mano sus drawables, estilos `v31` ni `background.png`.
- **Permisos:** `RECORD_AUDIO`, `INTERNET`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE` y `POST_NOTIFICATIONS` están en `android/app/src/main/AndroidManifest.xml`, junto al `<service>` de `flutter_foreground_task` con `foregroundServiceType="microphone"`. Cualquier permiso nuevo va ahí. No pidas la exención de optimización de batería: se decidió no mostrarla.

## Linting, pruebas y verificación

El linter es el analizador de Flutter con `flutter_lints` (`analysis_options.yaml`). En CI se ejecuta `flutter pub get --enforce-lockfile`, `flutter analyze --fatal-infos` y `flutter test --reporter expanded`:

```bash
cd mobile_emisor
flutter pub get --enforce-lockfile
flutter analyze --fatal-infos
flutter test --reporter expanded
```

En este entorno Flutter está instalado en Windows, no en WSL: los scripts `flutter` no se ejecutan directamente desde WSL por los finales de línea `CRLF`. Invoca el `.bat` de Windows a través de `cmd.exe` ajustando la ruta a tu instalación real:

```bash
cmd.exe /c "C:\\ruta\\flutter\\bin\\flutter.bat pub get --enforce-lockfile"
cmd.exe /c "C:\\ruta\\flutter\\bin\\flutter.bat analyze --fatal-infos"
cmd.exe /c "C:\\ruta\\flutter\\bin\\flutter.bat test --reporter expanded"
```

Los tests Dart cubren `PcmPacketizer`, las constantes generadas, el nivel de audio, las métricas del enlace, la máquina de estados del latido (`test/heartbeat_test.dart`: cadencia, timeout, reinicio por `CSPKPONG`, rechazo de pongs inválidos o de otro remitente, caída única y reset), el formateo del tiempo de streaming y el mapeo de errores a mensajes seguros. No hay tests de socket ni de UI. El diseño de Figma es una guía, no un contrato pixel-perfect: no agregues tests de golden/imágenes ni comparaciones automáticas para perseguir fidelidad visual; si hace falta un ajuste, se cambia el widget.

El job `protocol` de CI verifica además `python tools/generate_protocol.py --check` y ejecuta `python -m unittest discover -s tools/tests -v` desde la raíz. Para probar la app en un dispositivo usa `flutter run` (ver [`docs/development.md`](docs/development.md#running-the-project)) con el receptor encendido en la misma red WiFi y el firewall permitiendo UDP en el puerto 5005; el receptor debe registrar la conexión del emisor.

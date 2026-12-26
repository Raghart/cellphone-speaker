# AGENTS.md — Emisor (Flutter/Android)

App Android que captura el micrófono y envía PCM por UDP al receptor de la PC.
Contexto general y contrato de protocolo: [`../AGENTS.md`](../AGENTS.md) y
[`../README.md`](../README.md). Aquí solo el detalle del emisor.

## Estructura de `lib/`

| Archivo | Responsabilidad |
| --- | --- |
| `main.dart` | Arranque de `EmisorApp` y tema. Sin lógica de audio. |
| `audio/audio_protocol.dart` | Constantes del protocolo (formato, tamaño de paquete, puerto fijo, `CSPKPING`/`CSPKPONG` y cadencia/timeout del latido), generadas desde `../protocol.json` (no editar a mano). |
| `audio/pcm_packetizer.dart` | `PcmPacketizer`: acumula trozos arbitrarios y emite bloques de tamaño fijo. |
| `audio/audio_level.dart` | `AudioLevelMeter` y `pcm16Level`/`pcm16Rms`: nivel de volumen actual (RMS en dBFS) suavizado a partir del PCM para el visualizador de audio de la UI. |
| `audio/link_metrics.dart` | `AudioLinkMetrics` y `LinkMetricsTracker`: latencia, pérdida y calidad del enlace a partir del latido. |
| `audio/heartbeat.dart` | `HeartbeatMonitor` e `isPongPacket()`: máquina de estados testeable del latido (ping por tick, timeout, validación de `CSPKPONG` por paquete y remitente, métricas y caída de conexión única), sin sockets ni timers propios. |
| `audio/audio_error.dart` | `AudioSenderErrorKind` y `AudioSenderException`: categorías internas de error (permiso, micrófono, red, captura) con el detalle técnico solo para diagnóstico. |
| `audio/udp_audio_sender.dart` | `discoverReceiver()` por broadcast y `AudioUdpSender` (captura + socket + envío + cableado del latido con `HeartbeatMonitor` + métricas + nivel de audio). |
| `background/foreground_task_service.dart` | Servicio en primer plano: inicializa el plugin y arranca/actualiza/detiene la notificación con el mensaje de streaming. |
| `background/streaming_task_handler.dart` | `TaskHandler` mínimo del servicio y punto de entrada del isolate de la notificación; no tiene lógica de botones. |
| `ui/emisor_page.dart` | Composición de la pantalla: observa al controlador y arma los widgets. Sin lógica de conexión. |
| `ui/emisor_controller.dart` | `EmisorController`: estado de conexión/grabación, acciones (`connect`, `toggleRecording`, `closeConnection`), avisos de error y bucle de reconexión. |
| `ui/emisor_error.dart` | `EmisorError` y `emisorErrorForSender()`: traducen errores internos a títulos y mensajes seguros en inglés, sin detalles técnicos. |
| `ui/emisor_state.dart` | `EmisorState` (`disconnected` / `searching` / `connected` / `streaming` / `reconnecting` / `error`), compartido por controlador y widgets. |
| `ui/streaming_time.dart` | `formatStreamingDuration()`: formatea el tiempo de streaming como `m:ss` o `h:mm:ss`; `formatStreamingNotification()` arma el texto de la notificación. |
| `ui/widgets/` | Widgets de presentación: `EmisorAppBar` (título y bajada, sin badge; solo se muestra cuando hay receptor; el título **PocketMic** comparte el degradado `titleGradient`), `PanelFrame` (marco transparente de altura fija para las tarjetas centrales, sin fondo ni borde y con encabezado opcional), `DiscoveryPanel` (tarjeta con la animación Lottie del WiFi y debajo, centrados, el título/bajada de la app y el consejo o detalle de estado), `WifiAnimation` (Lottie `assets/animations/WiFi Connecting.json` en bucle, con icono estático de respaldo), `StreamingPanel` (tiempo de streaming en números grandes arriba, visualizador de audio a todo el ancho y métricas del enlace en cuadritos abajo), `AudioVisualizer` (onda estilo Siri de `siri_wave`: línea quieta en reposo y onda que sigue el nivel mientras hay voz, sin historial) y `ConnectionAction` (botón píldora **Find a receiver** con lupa de Lucide o botón circular de grabación con degradado, halo pulsante y respuesta al pulsar, iconos de Lucide (`mic`/`square`), con el pie *Tap to record/stop* y el pequeño botón **Close connection** a la izquierda del botón de grabar). |
| `theme/emisor_theme.dart` | Paleta (`EmisorColors`, morado oscuro con toque de negro y degradado `backgroundGradient`) y `ThemeData` único (`EmisorTheme.dark`), alineados con el mockup de Figma. Los widgets toman colores de aquí o del `ColorScheme`, sin hex sueltos. Semántica de color: azul (`accentBlue`) para buscar conectar, morado (`record`) para grabar y rojo de salida (`danger`/`dangerSurface`) para **Close connection**. |
| `theme/emisor_typography.dart` | Tipografía con tres familias de `google_fonts`: Space Grotesk para títulos/encabezados, Barlow Condensed para el cronómetro y Manrope para texto de apoyo, botones y etiquetas. |

## Flujo de datos

1. `EmisorPage._connect()` llama a `discoverReceiver()`.
2. `discoverReceiver` ata un `RawDatagramSocket` efímero (puerto 0), habilita
   broadcast, envía `CSPKPING` a `255.255.255.255:5005` y lo repite cada 1 s
   durante una espera de 5 s a `CSPKPONG`. Devuelve la IP y el puerto del
   datagrama de respuesta, o `null` ante timeout o `SocketException`. Si no hay
   receptor, `EmisorController` deja el mensaje de
   `EmisorError.receiverNotFound` en `statusMessage` (marcado como error con
   `statusMessageIsError`), que la tarjeta muestra en rojo como consejo, y
   vuelve al estado inicial.
3. Al grabar, `AudioUdpSender.start()` realiza: permiso de micrófono →
   socket UDP → `AudioRecorder.startStream` con PCM16 mono 48 kHz. El destino
   es la dirección devuelta por el descubrimiento.
4. Cuando el envío arranca, `EmisorController` pide a `ForegroundTaskService`
   que inicie el servicio en primer plano con tipo `microphone` y una
   notificación permanente (*Streaming to local receiver (0:32).*). Si Android
   deniega las notificaciones o el servicio no arranca, `EmisorController`
   guarda el aviso en `alertMessage` y la pantalla lo muestra en rojo bajo el
   panel, pero la transmisión continúa.
5. Cada trozo del stream calcula su nivel de volumen (`AudioLevelMeter`, RMS a
   dBFS y suavizado) y lo publica en `AudioUdpSender.audioLevel`; el controlador
   lo reexpone como `audioLevel` para la UI. Después el trozo entra en
   `PcmPacketizer` y cada paquete completo
   se envía al receptor. Los bytes sobrantes quedan para el siguiente trozo. El
   protocolo UDP no cambia: el nivel solo alimenta la UI.
6. En paralelo, un `Timer.periodic` llama a `HeartbeatMonitor.onTick()` cada
   1 s; si toca, `AudioUdpSender` envía `CSPKPING` por el mismo socket y pasa
   cada datagrama recibido a `HeartbeatMonitor.handleDatagram()`. Si pasan
   3 s sin respuesta válida (o falla el envío), el monitor marca la conexión
   perdida una sola vez y `AudioUdpSender` emite `connectionLost`. Cada
   ping/pong actualiza `LinkMetricsTracker` dentro del monitor y publica las
   métricas en `linkMetrics`.
7. `EmisorController` reacciona a `connectionLost`: pasa a `reconnecting`,
   detiene el envío, cambia la notificación a *Connection lost. Reconnecting…*
   y reintenta `discoverReceiver()` con espera creciente hasta recuperar al
   receptor; entonces reinicia el envío y restaura el texto de la notificación.
   `closeConnection()` y `dispose()` cancelan ese bucle y detienen el servicio.
8. `stop()` cancela el latido y las suscripciones, detiene el grabador, cierra
   el socket y descarta el resto incompleto. `dispose()` además libera el
   grabador. La transmisión se detiene solo desde la app; la notificación no
   tiene botones.

## Convenciones y puntos delicados del emisor

- **Import de UI:** el proyecto importa `package:material_ui/material_ui.dart`
  (dependencia `material_ui` en `pubspec.yaml`), no `package:flutter/material.dart`.
  Mantén ese import para no romper la compilación.
- **Colores de la UI:** el tema vive solo en `theme/emisor_theme.dart`
  (`EmisorColors` + `EmisorTheme.dark`, aplicado en `main.dart`). Usa esos
  tokens o el `ColorScheme` del tema; no introduzcas `Color(...)` ni colores
  Material sueltos en los widgets.
- **Tipografía:** todo se centraliza en `theme/emisor_typography.dart`: Space Grotesk (títulos), Barlow Condensed (cronómetro) y Manrope (texto secundario y controles). No uses familias fuera de esas tres ni `fontFamily` sueltos en los widgets; los estilos parten del `textTheme` del tema.
- **Dependencias de presentación:** `google_fonts` (tipografía),
  `flutter_animate` (animaciones declarativas), `phosphor_flutter` y
  `lucide_icons_flutter` (iconos), `flutter_svg` (vectores), `siri_wave` (onda
  del visualizador de audio) y `lottie` (animación del logo WiFi). Son
  solo herramientas de UI: no deben introducir
  lógica de conexión ni de audio. `google_fonts` descarga las fuentes la
  primera vez; si la app debe funcionar sin red, empaqueta los `.ttf` como
  assets y declara la familia en `pubspec.yaml`.
- **Chunks del micrófono:** `record` no garantiza tamaños. Nunca envíes un trozo
  directamente; todo pasa por `PcmPacketizer` con `AudioProtocol.bytesPerPacket`.
- **Errores posteriores a `start`:** los fallos del micrófono se publican en
  `AudioUdpSender.errors` como `AudioSenderException` con su
  `AudioSenderErrorKind`; `EmisorController` los traduce con
  `emisorErrorForSender()` a un `EmisorError`, pasa a `error` y deja el título y
  el mensaje en la tarjeta. Las caídas de red se publican en
  `AudioUdpSender.connectionLost` y pasan a `reconnecting`, no a `error`; la
  reconexión no muestra avisos extra, el estado de la UI ya la indica. No lances
  excepciones desde los callbacks.
- **Mensajes de error seguros:** lo que ve el usuario vive solo en
  `ui/emisor_error.dart` (títulos y mensajes en inglés, genéricos y
  accionables). Nunca interpoles `$error`, `toString()`, nombres de plugins,
  códigos ni detalles de socket en `statusMessage`, `alertMessage` o en la
  notificación. El detalle técnico va únicamente a `debugPrint` o al `cause`
  de `AudioSenderException`. Al añadir un error nuevo, añade su categoría,
  su mensaje seguro y el test de mapeo en `test/emisor_error_test.dart`.
- **Sin avisos emergentes:** la app no usa snackbars. Los errores se leen en el
  panel (el detalle en rojo) y los avisos secundarios del servicio en primer
  plano en la línea roja sobre el botón (`alertMessage`). El aviso desaparece al
  detener, cerrar la conexión o pasar a `error`.
- **Fallo de limpieza:** `closeConnection()` y los fallos al detener la captura
  no deben dejar `isBusy` bloqueado ni pisar el estado que provocó el usuario;
  se registran en el log y la UI vuelve a un estado utilizable.
- **Suscripciones y ciclo de vida:** `EmisorController.dispose()` cancela sus
  suscripciones (errores, caída de conexión y nivel de audio), libera el sender
  y detiene el servicio en primer plano; `EmisorPage` solo crea y libera el
  controlador. El controlador ignora los `await` que terminan tras `dispose()`.
- **Servicio en primer plano:** el audio y el socket siguen en el isolate
  principal; `StreamingTaskHandler` solo mantiene el servicio, sin botones ni
  canal de comunicación con el isolate principal. La notificación muestra
  `Streaming to local receiver (m:ss).` (o `h:mm:ss`) y el ticker del cronómetro
  la actualiza cada segundo con el mismo tiempo que la pantalla. No muevas la
  captura al `TaskHandler`: duplicaría el estado del envío. `stopWithTask` debe quedar en
  `false` (también en `AndroidManifest.xml`): al bloquear la pantalla Android
  pausa la Activity y el servicio se detendría, cortando el audio. Con `false`
  el servicio y la notificación siguen activos hasta que el usuario detiene la
  transmisión desde la app.
- **Idioma de la interfaz:** todo texto visible para el usuario (títulos,
  botones, mensajes, tooltips y la sección de estado) va **en inglés**. Es una
  preferencia de producto del emisor. Los comentarios y la documentación pueden
  seguir en español.
- **Estado de UI:** `EmisorState` define `disconnected` / `searching` /
  `connected` / `streaming` / `reconnecting` / `error`. Mientras no hay receptor
  (`disconnected`, `searching` y `error`) se muestra `DiscoveryPanel`, la
  tarjeta con la animación Lottie del WiFi (`WifiAnimation`, en bucle) y debajo,
  centrados, el título **PocketMic** (o el título de búsqueda/error), su bajada
  y el consejo o detalle de estado. En el estado inicial la barra superior
  (`EmisorAppBar`) no se muestra; aparece cuando hay receptor para mantener el
  título y la bajada en la pantalla de streaming. El panel ya no tiene
  encabezado: sin etiqueta **LOCAL NETWORK** ni píldora de estado, y el texto
  **Find a receiver** vive en el botón inferior. Cuando hay receptor
  (`connected`, `streaming` y `reconnecting`) se muestra `StreamingPanel`, que
  quita el antiguo cuadrito de estado y muestra arriba el tiempo de streaming en
  números grandes; en el centro `AudioVisualizer`, el nivel actual del
  micrófono a todo el ancho; abajo, latencia, pérdida y calidad en cuadritos.
  El estado sigue reflejándose en el color de la onda y en el texto del botón
  inferior (*Tap to stop* / *Reconnecting…*). Ambos
  paneles usan `PanelFrame`, que fija una altura común (`PanelFrame.height`)
  para que la tarjeta no cambie de tamaño al pasar de desconectado a conectado
  y no pinta fondo ni borde (es transparente sobre el degradado de la
  pantalla); el encabezado es opcional y el cuerpo flexible (animación o
  visualizador) absorbe la diferencia de contenido. El encabezado y el pie
  conservan su margen horizontal dentro de `PanelFrame`, pero el cuerpo ocupa
  todo el ancho y la pantalla no añade margen lateral, así el visualizador
  llega a los bordes. La onda solo se anima con voz durante `streaming`; en
  reposo, silencio, Standby y Reconnecting queda una línea quieta. `EmisorPage`
  cruza ambos paneles con un `AnimatedSwitcher` (fundido y deslizamiento sutil)
  para que el paso de desconectado a conectado no sea brusco. `isBusy`
  deshabilita botones durante operaciones asíncronas. Al pasar a `error` se
  olvida el receptor y el botón vuelve a ser la píldora **Find a receiver** para
  reintentar; el detalle del error se muestra con letras rojas
  (`EmisorColors.error`) y el título permanece en blanco. El aviso de receptor
  no encontrado también se muestra en rojo aunque el estado vuelva al inicial. Los avisos del
  servicio en primer plano (`alertMessage`) se dibujan como una línea roja
  encima del botón inferior, sin snackbars. Durante `reconnecting` el botón de
  grabar queda deshabilitado y el pequeño botón **Close connection** sigue
  visible a su izquierda para cancelar la reconexión.
- **Tiempo de streaming:** `StreamingPanel` se muestra cuando hay receptor
  (`connected`, `streaming` o `reconnecting`). El cronómetro lo lleva
  `EmisorController` con un `Stopwatch` y un `Timer.periodic` de 1 s: empieza en
  0:00 al arrancar el streaming, se pausa en `reconnecting` y se reanuda al
  recuperar el receptor sin perder lo acumulado. Stop, Close connection, error y
  `dispose()` lo reinician a cero. El ticker también actualiza la notificación
  con `formatStreamingNotification()`, así que ambos tiempos coinciden. El
  formateo vive en `ui/streaming_time.dart`.
- **Métricas del enlace:** el cálculo sigue activo en `LinkMetricsTracker` y
  `EmisorController` expone `linkMetrics`; `StreamingPanel` las muestra en una
  fila compacta (latencia, pérdida y calidad) solo durante `streaming`; en
  `Standby` y `Reconnecting` muestra guiones para no enseñar datos obsoletos.
  La latencia es el RTT del latido dividido
  entre 2 (un sentido) y la pérdida es el porcentaje de pings resueltos sin
  `CSPKPONG`, no de paquetes de audio. Los umbrales de `LinkQuality` viven en
  `LinkMetricsTracker` (Good ≤ 60 ms y < 2 %; Fair ≤ 150 ms y < 10 %; el resto,
  Poor). Si cambias el cálculo, actualiza `test/link_metrics_test.dart`; no
  añadas números de secuencia al audio sin cambiar ambos protocolos y el
  receptor.
- **Visualizador de audio:** `AudioUdpSender` calcula el nivel con
  `AudioLevelMeter` sobre cada trozo PCM antes de empaquetarlo y lo publica en
  `audioLevel`; `EmisorController` lo reexpone como
  `ValueListenable<double>` en `audioLevel`, sin guardar historial. La escala
  es el RMS en dBFS (0 a -60 dB) con subida rápida y bajada lenta.
  `AudioVisualizer` escucha ese listenable directamente y dibuja una onda iOS 7
  de `siri_wave` con un `AnimationController` propio. Solo se considera voz por
  encima del umbral de nivel (con histéresis para evitar parpadeos): por debajo,
  o en Standby/Reconnecting, la amplitud baja gradualmente hasta la línea en
  reposo. Mientras se transmite el ticker sigue activo —aunque no haya voz— para
  que la onda responda al instante al volumen; solo se detiene al salir de
  *streaming*, cuando ya no gasta CPU en silencio. Con voz, la amplitud crece de forma
  proporcional al nivel (suavizada entre frames) y la animación corre. Stop,
  Close connection, error y el paso a Reconnecting ponen el nivel a cero. El
  protocolo y el tamaño de los paquetes no cambian.
- **Splash nativo:** la sección `flutter_native_splash` de `pubspec.yaml` usa
  `assets/logo/splash_logo.png` (1152×1152, con margen circular seguro) y el
  color de fondo `#0C0614` (`EmisorColors.background`). Tras cambiar la
  configuración, regenera los recursos con
  `dart run flutter_native_splash:create`; no edites a mano sus drawables,
  estilos `v31` ni `background.png`.
- **Permisos:** `RECORD_AUDIO`, `INTERNET`, `FOREGROUND_SERVICE`,
  `FOREGROUND_SERVICE_MICROPHONE` y `POST_NOTIFICATIONS` están en
  `android/app/src/main/AndroidManifest.xml`, junto al `<service>` de
  `flutter_foreground_task` con `foregroundServiceType="microphone"`. Un permiso
  nuevo debe ir ahí. No pidas la exención de optimización de batería: se decidió
  no mostrarla.

## Pruebas y verificación

Se prueban el empaquetador, las constantes generadas del protocolo, el nivel de
audio, las métricas del enlace, la máquina de estados del latido
(`test/heartbeat_test.dart`: cadencia, timeout, reinicio por `CSPKPONG`,
rechazo de pongs inválidos o de otro remitente, caída única y reset), el
formateo del tiempo de streaming y el mapeo de errores a mensajes seguros; no
hay tests de socket ni de UI. El contrato vive en `../protocol.json`: si
cambia, regenera con `python tools/generate_protocol.py` desde la raíz (CI
verifica con `--check` que no haya desalineación).

```bash
cd mobile_emisor
flutter test          # pcm_packetizer, audio_level, link_metrics, heartbeat, streaming_time y emisor_error
flutter analyze       # lints de flutter_lints (excluye build/ y android/)
```

**Entorno de desarrollo:** Flutter está instalado en **Windows**, no dentro de
WSL. Desde una terminal WSL, los scripts `flutter` no se ejecutan directamente
(fallan por los finales de línea `CRLF`); invoca el `.bat` de Windows a través de
`cmd.exe`, ajustando la ruta a la instalación real:

```bash
cmd.exe /c "C:\\Users\\Rafae\\flutter\\bin\\flutter.bat analyze"
cmd.exe /c "C:\\Users\\Rafae\\flutter\\bin\\flutter.bat test"
```

El diseño de Figma es una guía, no un contrato pixel-perfect: no agregues tests
de golden/imágenes ni comparaciones automáticas para igualarlo. Si hace falta un
ajuste visual, se cambia el widget directamente.

Para correr la app (desde Windows o con el mismo patrón de `cmd.exe`):

```bash
flutter run
```

Éxito = el receptor imprime `Emisor conectado` y `Audio recibido`. Si no
aparecen, revisa que el receptor esté en marcha, en la misma red WiFi y que el
firewall permita UDP en el puerto 5005.

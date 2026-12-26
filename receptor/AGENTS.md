# AGENTS.md — Receptor (Python/Windows)

Aplicación de Windows que recibe PCM del emisor por UDP y lo reproduce en VB-CABLE. Este archivo resume la estructura y las reglas técnicas para modificarla; el contrato compartido y el contexto general están en [`../AGENTS.md`](../AGENTS.md), [`../README.md`](../README.md) y [`../docs/architecture.md`](../docs/architecture.md). El uso, requisitos e instalación están en [`README.md`](README.md).

## Mapa del código

| Ruta | Responsabilidad |
| --- | --- |
| `receptor.py` | Único punto de entrada: configura el log, resuelve VB-CABLE, abre reproductor y receptor, inicia la bandeja y avisa de errores fatales. |
| `tray.py` | Icono `pystray` y menú de bandeja: abrir log, abrir carpeta del log y detener el receptor. |
| `log_config.py` | Configuración del log rotativo en `%LOCALAPPDATA%\PocketMic\receptor.log` (consola al ejecutar desde fuente, archivo en el `.exe`). |
| `protocol.py` | Constantes del protocolo generadas desde `../protocol.json`; no editar a mano. |
| `audio/vb_cable.py` | Busca candidatos de VB-CABLE, elige el formato compatible y valida la salida. |
| `audio/playback.py` | `play_audio_bytes()` para validar con un silencio y `CableStreamPlayer` para el flujo continuo con búfer. |
| `net/udp_receiver.py` | Socket UDP en `0.0.0.0:5005`: responde `CSPKPING` con `CSPKPONG` y entrega al reproductor solo paquetes de tamaño exacto. |
| `assets/pocketMicLogo.png` | Icono circular propio de la bandeja; no tocar las imágenes de `mobile_emisor/assets/logo/`. |
| `receptor.spec`, `build_exe.ps1` | Empaquetado con PyInstaller en `dist/PocketMicReceptor.exe`. |
| `pyproject.toml` | Configuración de Ruff (`target-version = "py312"`, reglas `E4/E7/E9/F`, excluye `build/` y `dist/`). |
| `tests/` | Tests locales con `sounddevice` simulado mediante `tests/_support.py`. |

## Flujo de datos

1. `receptor.py` configura el log, exige una salida VB-CABLE válida a 48 kHz mediante `resolve_cable_output(required_sample_rate=SAMPLE_RATE)` y registra el dispositivo elegido. Si no encuentra o no puede validar VB-CABLE, el arranque falla.
2. Abre `CableStreamPlayer` y un `UdpAudioReceiver` en `0.0.0.0:5005` (puerto y host fijos, sin CLI ni argumentos) y registra la dirección de escucha.
3. `TrayApp.start()` corre el bucle de `pystray` desacoplado en su propio hilo (`run_detached`) para dejar libre el hilo principal y atender Ctrl+C; la recepción corre en otro hilo de fondo. Al detenerla desde la bandeja o al terminar la recepción se cierra el socket, se espera al hilo de recepción y se quita el icono.
4. `UdpAudioReceiver.serve_forever()` recibe con timeout de 0.5 s para atender `close()` aunque no llegue audio. Si el datagrama es exactamente `PING_PACKET`, responde `PONG_PACKET` al remitente y no reproduce nada; ese mismo intercambio sirve para el descubrimiento y para el latido del emisor.
5. Solo los datagramas de exactamente `BYTES_PER_PACKET` bytes se pasan a `CableStreamPlayer.write()`; cualquier otro tamaño se descarta. Un cambio de dirección de origen se trata como emisor nuevo: se resetea el reproductor y se registran `Emisor conectado`/`Emisor desconectado`.
6. Al cerrar se liberan reproductor y socket y se registran las advertencias de búfer (`report()`): frames descartados por retraso acumulado o underflows.

## Invariantes y puntos delicados

- **VB-CABLE es obligatorio.** No hay salida de respaldo. Si `CABLE Input` no existe o falla la validación, el receptor termina con error; no agregues un fallback silencioso.
- **Selección de dispositivo:** `resolve_cable_output` ordena los candidatos según `HOST_API_PREFERENCE` (WASAPI → WDM-KS → DirectSound → MME) y valida cada uno reproduciendo 100 ms de silencio. `pick_playback_format` exige 48 kHz y usa estéreo si el dispositivo lo admite; `convert_channels` solo duplica mono a estéreo (no reduce canales).
- **Búfer continuo:** `CableStreamPlayer` espera 100 ms de prebúfer antes de sonar y, si acumula más de 500 ms, descarta los frames más antiguos completos. El callback de PortAudio corre en su propio hilo: todo acceso al búfer pasa por `self._lock` y cualquier recorte debe ser múltiplo de frame. `play_audio_bytes` usa callback porque WDM-KS no admite escritura bloqueante y falla si detecta underflow.
- **Logs:** registra solo eventos diagnósticos (arranque, dispositivo, dirección de escucha, conexión/desconexión, fallos al responder el sondeo, advertencias de audio y errores fatales con traza). No agregues contadores por paquete ni resúmenes de bytes: eran ruido de desarrollo. La configuración de consola/archivo y la rotación viven en `log_config.py`; no las dupliques en otros módulos.
- **Sin CLI ni versiones alternativas:** una sola versión que escucha en `0.0.0.0:5005` y se empaqueta con PyInstaller. No agregues argumentos, modo texto ni dependencias de PowerShell en tiempo de ejecución.
- **Bandeja:** el primer ítem del menú es el predeterminado (abrir log). Si el log o su carpeta no existen, o si abrir falla, se avisa con una notificación de la bandeja en lugar de tumbar el receptor. `receptor.py` sigue siendo el único punto de entrada y no se lanza un segundo proceso.
- **Empaquetado:** el `.spec` debe seguir incluyendo `sounddevice`, `_sounddevice_data` (DLL de PortAudio), el backend `pystray._win32` y el icono circular. No se genera al correr los tests; los pasos para construir el `.exe` están en [`README.md`](README.md#packaging).
- **WSL:** el receptor real debe ejecutarse con el Python de Windows (`py.exe -3.12`) porque WSL no accede a los dispositivos de audio de Windows. Los tests sí pueden correr en WSL/Linux.
- **Protocolo compartido:** no edites `protocol.py` a mano; cambia `../protocol.json` y ejecuta `python tools/generate_protocol.py` desde la raíz.

## Linting, pruebas y verificación

Ruff es el linter del receptor. En CI se instala `ruff==0.17.0` y se ejecuta `ruff check .` desde `receptor/` junto con los tests en Python 3.12:

```bash
cd receptor
python -m pip install "ruff==0.17.0"
ruff check .
python -m unittest discover -s tests -v
```

En Windows, con el Python del receptor:

```bash
cd receptor
py -3.12 -m ruff check .
py -3.12 -m unittest discover -s tests -v
```

Los tests sustituyen `sounddevice` por un doble en memoria (`tests/_support.py`, que se instala al importarlo) y `pystray` por un doble en `test_tray.py`; nunca abren VB-CABLE ni tocan audio real. Cubren el flujo UDP y filtrado por tamaño, el búfer (prebúfer, overflow, underflow, reset), conversión de canales, el arranque/parada de `receptor.py`, el log y la bandeja simulada. El empaquetado real con PyInstaller no está cubierto por tests.

El job `protocol` de CI verifica además `python tools/generate_protocol.py --check` y ejecuta `python -m unittest discover -s tools/tests -v` desde la raíz. Para una prueba real con audio en Windows, arranca `receptor/receptor.py`, envía con el emisor y revisa el log y el audio en la aplicación que escucha `CABLE Output`; el formato del log está documentado en [`README.md`](README.md#log-file).

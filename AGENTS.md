# AGENTS.md — Guía general

Este repositorio convierte un teléfono Android en un micrófono inalámbrico: el
teléfono captura audio y lo envía por UDP a una PC con Windows, que lo reproduce
en VB-CABLE. Solo hay dos aplicaciones pequeñas que trabajan juntas.

Este archivo es la guía **general**. Cada componente tiene su propio AGENTS.md
con el detalle de su código:

- **Emisor (Flutter/Android):** [`mobile_emisor/AGENTS.md`](mobile_emisor/AGENTS.md)
- **Receptor (Python/Windows):** [`receptor/AGENTS.md`](receptor/AGENTS.md)

La fuente de verdad sobre el diseño es el [README.md](README.md). Léelo antes de
asumir arquitectura, protocolo o requisitos.

## Mapa del repositorio

| Ruta | Contenido |
| --- | --- |
| [`protocol.json`](protocol.json) | Fuente de verdad del contrato compartido entre emisor y receptor. |
| [`tools/generate_protocol.py`](tools/generate_protocol.py) | Genera `receptor/protocol.py` y `mobile_emisor/lib/audio/audio_protocol.dart` desde `protocol.json`. |
| [`mobile_emisor/`](mobile_emisor/) | App Android en Flutter/Dart. Captura el micrófono y envía PCM por UDP. |
| [`mobile_emisor/lib/audio/`](mobile_emisor/lib/audio/) | Protocolo, empaquetado y envío UDP. |
| [`mobile_emisor/lib/background/`](mobile_emisor/lib/background/) | Servicio en primer plano y notificación mientras se transmite. |
| [`mobile_emisor/lib/ui/`](mobile_emisor/lib/ui/) | Pantalla de conexión y grabación. |
| [`receptor/`](receptor/) | App en Python 3.12 para Windows (código fuente y `.exe`). Recibe y reproduce en VB-CABLE. |
| [`receptor/tray.py`](receptor/tray.py) | Icono de la bandeja del sistema para abrir el log o detener el receptor. |
| [`receptor/assets/`](receptor/assets/) | Copia circular del logo usada solo como icono de la bandeja. |
| [`receptor/audio/`](receptor/audio/) | VB-CABLE y reproducción. |
| [`receptor/net/`](receptor/net/) | Socket UDP y respuesta al sondeo. |
| [`receptor/tests/`](receptor/tests/) | Tests locales con `sounddevice` simulado. |
| [`mobile_emisor/test/`](mobile_emisor/test/) | Tests Dart del empaquetador PCM. |
| [`herramientas/emisor_prueba.py`](herramientas/emisor_prueba.py) | Emisor simulado en Python: sondeo y tono de prueba por UDP. |
| [`.github/workflows/`](.github/workflows/) | CI (`ci.yml`, ramas/PRs) y CD (`release.yml`, se dispara con tags `v*`, exige CI verde del commit y publica APK + EXE en la release). |

## Contrato compartido (lo más importante)

Emisor y receptor deben coincidir exactamente. La **fuente de verdad** es [`protocol.json`](protocol.json) en la raíz. No edites a mano los archivos generados; cambia el JSON y ejecuta:

```bash
python tools/generate_protocol.py
```

Archivos generados (se commitean porque Dart y Python los necesitan sin correr el script):

- [`mobile_emisor/lib/audio/audio_protocol.dart`](mobile_emisor/lib/audio/audio_protocol.dart)
- [`receptor/protocol.py`](receptor/protocol.py)

El generador valida el contrato y deriva `SAMPLE_WIDTH_BYTES` y `BYTES_PER_PACKET`. Para comprobar que los archivos están al día:

`python tools/generate_protocol.py --check` (también corre en CI junto con `python -m unittest discover -s tools/tests -v`).

Contrato actual:

- **Formato:** PCM 16 bits con signo, little-endian, mono, 48 kHz, sin cabecera.
- **Paquete:** 20 ms de audio = **1920 bytes**. Cada datagrama UDP es un paquete completo; el receptor ignora cualquier datagrama con otro tamaño.
- **Puerto:** fijo en **5005** para el sondeo y el audio; no hay que configurarlo.
- **Descubrimiento:** el emisor envía `CSPKPING` (8 bytes) por broadcast UDP (`255.255.255.255:5005`); el receptor responde `CSPKPONG` desde el mismo socket/puerto y el emisor usa la IP de origen como destino del audio. Sin respuesta, el emisor no se conecta.
- **Latido y reconexión:** durante la transmisión el emisor repite `CSPKPING` cada 1 s por el socket de audio y espera `CSPKPONG`. Si pasan 3 s sin respuesta, considera perdida la conexión, deja de enviar y reintenta el descubrimiento hasta recuperar al receptor. El receptor no cambia: ya responde cualquier `CSPKPING` con `CSPKPONG`.
- **Transporte:** UDP, pensado para WiFi local; se tolera pérdida de paquetes.

Si cambias el formato, los paquetes o el sondeo, edita **solo `protocol.json`**, regenera con `python tools/generate_protocol.py` y actualiza el README raíz. No inventes otro lugar con estas constantes ni edites los archivos generados a mano.

## Flujo extremo a extremo

1. El usuario pulsa el botón de búsqueda (lupa) en el emisor → sondeo `CSPKPING`.
2. El receptor responde `CSPKPONG` y queda escuchando.
3. El emisor captura el micrófono, reempaqueta a 1920 bytes y envía por UDP.
   Mientras tanto sondea al receptor cada segundo y mantiene un servicio en
   primer plano con una notificación que avisa de que el micrófono está activo.
4. El receptor filtra por tamaño, encola el PCM y lo reproduce en VB-CABLE.
5. Si el receptor deja de responder, el emisor pasa a *Reconnecting* y vuelve a
   buscarlo; al recuperarlo reanuda el envío.
6. Mientras el receptor está activo, muestra un icono en la bandeja de Windows
   desde el que se puede abrir el log o detener el receptor. Al detenerlo se
   cierra también el icono.
7. Al cambiar de emisor o reiniciar, el receptor vacía su búfer.

## Buenas prácticas de código

- **Pregunta sobre decisiones de diseno:** si al implementar una tarea surge una duda de alcance, diseño, arquitectura o comportamiento relevantes, avisa al usuario, plantea la duda y espera su respuesta.
- **Cambios pequeños y enfocados:** una tarea por cambio; evita refactors no
  relacionados.
- **Sigue el estilo existente:** Dart/Flutter, Kotlin/Android y Python. Respeta
  nombres y estructura de cada módulo.
- **Legibilidad primero:** código claro antes que soluciones "ingeniosas".
- **Sin código muerto ni duplicación:** elimina lo que no se use; extrae lógica
  repetida.
- **Código modular:** trabaja siempre en módulos separados por responsabilidad
  (por ejemplo protocolo, red, audio, UI). Cada módulo agrupa funciones que
  operan sobre su propia sección y expone una interfaz clara. El archivo `main`
  (o el punto de entrada de cada app) debe quedar lo más simple posible: solo
  orquesta módulos, sin lógica de negocio. Evita archivos monolíticos y separa
  en un módulo nuevo en cuanto una responsabilidad crezca.
- **Errores explícitos:** no silencies excepciones. Captura solo lo que sepas
  manejar. En Dart/Kotlin evita `!`/`!!` salvo que sea seguro.
- **Recursos:** cierra sockets, streams y suscripciones (`with`, `try/finally`,
  `dispose`). No asumas que UDP entrega todo.
- **Concurrencia:** en Flutter/Kotlin respeta el ciclo de vida y no bloquees el
  hilo principal; en Python protege el estado compartido y cierra hilos/streams.
- **Pruebas:** agrega o actualiza tests cuando cambies lógica. Si no hay
  infraestructura para algo, dilo en lugar de inventarla. Si tocas
  `protocol.json` o el generador, corre también los tests de
  `tools/tests` y `--check`. No agregues tests de
  golden/imágenes ni comparaciones automáticas para perseguir fidelidad
  visual con Figma: el diseño es una guía y se ajusta directamente en el
  widget cuando haga falta.
- **Dependencias:** justifica cada dependencia nueva; prefiere la librería
  estándar o lo que ya está en uso.
- **Configuración:** no hardcodees IPs ni secretos; usa argumentos o
  `--dart-define`.

## Documentación

- Actualiza el [README.md](README.md) en el mismo cambio cuando varíen el
  comportamiento, la arquitectura, el protocolo o los requisitos.
- Actualiza el AGENTS.md del componente (y este si cambia la estructura global)
  cuando cambien archivos, responsabilidades o flujos de trabajo.
- Mantén la documentación breve y al día. **No toques [`TODO.md`](TODO.md):** es
  personal del usuario.

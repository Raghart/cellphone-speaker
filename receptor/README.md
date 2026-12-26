# Receiver

The receiver is the PC half of PocketMic. It is a Windows application that listens over UDP for the audio captured by the Android sender, answers its probe (`CSPKPING` → `CSPKPONG`) so the app can find it on the network, and plays the incoming PCM into VB-CABLE. That virtual device exposes the phone's microphone as `CABLE Output`, which Discord, OBS, Zoom or any other application can select as an input.

While it runs, it shows a circular microphone icon in the Windows system tray. Double-click it to open the log; right-click it to open the log folder or stop the receiver. The packaged `.exe` logs to `%LOCALAPPDATA%\PocketMic\receptor.log`. If it cannot start (for example, VB-CABLE is missing), the `.exe` shows a native Windows dialog box with the error.

## Requirements

### System requirements

- **Windows PC**: the receiver only runs on Windows: it plays audio through the Windows audio stack into VB-CABLE and shows a system tray icon.
- **VB-CABLE**: required virtual audio device. Install it from [VB-Audio](https://vb-audio.com/Cable/) and reboot; the `CABLE Input` output must exist. There is no fallback to a physical output: if it is missing or cannot be opened, the receiver exits with an error.

### Python dependencies

Dependencies are listed in [requirements](requirements.txt) with pinned versions. Install them into the Python interpreter that runs the receiver:

- **`sounddevice`**: plays the received PCM through PortAudio into the VB-CABLE output device.
- **`pystray`**: creates the Windows system tray icon and its menu (open log, open log folder, stop receiver).
- **`Pillow`**: loads the PNG image used as the tray icon.

```bash
py -3.12 -m pip install -r receptor/requirements.txt
```

PyInstaller is only needed to build the `.exe` (see [Packaging](#packaging)).

## Quick start (user)

Download [PocketMicReceptor.exe](https://github.com/Raghart/pocketmic/releases/download/v1.0.0/PocketMicReceptor.exe) from [Releases](https://github.com/Raghart/pocketmic/releases) and double-click it. It starts listening on port `5005`, plays audio into VB-CABLE and shows its icon in the Windows system tray. It does not require Python.

Then open the sender app on the phone (same WiFi network) and select `CABLE Output` as the microphone in the app where you want to use it.

### Run at Windows startup (optional)

To make the receiver ready whenever you turn on the PC, put `PocketMicReceptor.exe` in a fixed folder and create a shortcut to it in Windows' Startup folder:

1. Press `Win+R`, type `shell:startup` and press Enter.
2. Right-click inside the folder → **New → Shortcut**, browse to `PocketMicReceptor.exe` and finish.
3. Sign out and back in (or reboot) to verify it. The receiver starts in the system tray; use its icon to open the log or stop it.

Only one copy can run at a time: if it is already running, stop it from the tray icon before opening the `.exe` again.

## Development

To run the receiver from source on a Windows PC with **VB-CABLE** and **Python 3.12** installed, from the repository root:

```bash
py -3.12 -m pip install -r receptor/requirements.txt
py.exe -3.12 receptor/receptor.py
```

## Packaging

The packaged receiver is published in [Releases](https://github.com/Raghart/pocketmic/releases) and is built with PyInstaller. To build it yourself on Windows, the result is placed in `receptor/dist/PocketMicReceptor.exe`:

```powershell
py -3.12 -m pip install pyinstaller
cd receptor
.\build_exe.ps1
```

## Concurrency & buffering

The receiver has to bridge two clocks that do not match: UDP packets arrive in bursts over WiFi, while VB-CABLE consumes audio at a fixed 48 kHz. `CableStreamPlayer` (in `receptor/audio/playback.py`) absorbs that mismatch with a shared buffer between two threads: the network thread appends complete 1920-byte packets to it, and PortAudio's audio callback copies frames out when the device needs them. Both threads access the buffer under the same lock, so neither blocks on the other's I/O. 

Playback waits until 100 ms of audio is buffered before starting, so WiFi jitter does not cause glitches. If audio piles up, the buffer never grows past 500 ms: the oldest whole frames are dropped to keep latency bounded (drops are logged as a warning on shutdown).

A callback is used instead of a blocking write because `sounddevice`'s blocking API is not supported by WDM-KS, the host API through which VB-CABLE is often exposed, and because callbacks follow the device clock, which is what glitch-free playback needs. On the sender side, `PcmPacketizer` does the inverse job: it buffers leftover bytes from microphone chunks so it only emits full 1920-byte packets, keeping the receiver's filter and buffer frame-aligned.

## Log file

The receiver only logs what helps diagnose the errors that might come up:

- Startup and shutdown.
- The chosen VB-CABLE output, sample rate and channels.
- The listening address.
- Sender connected / disconnected.
- Failures replying to a probe, audio warnings and fatal errors with traceback.

Per-packet counters and periodic byte summaries are intentionally not logged. The file rotates at 1 MB and keeps 3 backups. When run from source, messages go only to the console and no log file is created; the packaged `.exe` writes only to the file. Open the log or its folder from the system tray menu.

## Project structure

The logic is split into modules:

```text
receptor/
├── receptor.py               # Single entry point: logging, receiver, tray and fatal errors
├── tray.py                   # pystray icon: open the log, open the log folder or stop the receiver
├── log_config.py             # Rotating log file at %LOCALAPPDATA%\PocketMic\receptor.log
├── protocol.py               # Generated from ../protocol.json: audio format and probe packets
├── requirements.txt          # Python 3.12 dependencies (sounddevice, pystray, Pillow)
├── build_exe.ps1             # Builds dist\PocketMicReceptor.exe with PyInstaller
├── receptor.spec             # PyInstaller recipe: entry point, tray icon and bundled DLLs
├── AGENTS.md                 # Guide for agents/contributors working on the receiver
├── README.md                 # Receiver documentation (this file)
├── assets/                   # Circular logo used as the tray icon
├── audio/                    # VB-CABLE lookup, playback validation and continuous streaming
├── net/                      # UDP socket: probe response and PCM handoff to the player
└── tests/                    # Local tests that never touch real audio devices or pystray
```

## Tests

The tests are local and do not need Windows, VB-CABLE or audio devices: `sounddevice` is replaced by an in-memory double that stores what would have been played, and the tray tests replace `pystray` with an in-memory fake. They cover the main flow (`CSPKPING` probe, packet filtering and size, stereo conversion and output buffer), sender log events, the log path/writing setup and the tray menu actions (open log/folder, stop receiver, failure notifications).

```bash
cd receptor
python3 -m unittest discover -s tests -v
```

From Windows, with the receiver's Python:

```bash
py -3.12 -m unittest discover -s tests -v
```

## Troubleshooting (firewall, SmartScreen)

Windows Firewall blocks incoming connections to programs it does not recognize, and the receiver needs incoming UDP on port 5005. The first time you run it (`py -3.12` or the `.exe`), Windows may show the "Allow this app to communicate on private networks?" prompt: **allow it on private networks**. If it was dismissed or cancelled, or the network is marked as *Public*, the firewall silently drops the phone's packets. The symptom is that the sender does not find the receiver, or it looks connected but nothing is heard.

To fix it, go to **Windows Security → Firewall & network protection → Allow an app through firewall** and enable the receiver (`python.exe` or `PocketMicReceptor.exe`) for private networks (and public, if you use a network marked that way).
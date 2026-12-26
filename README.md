# PocketMic

[![CI](https://github.com/Raghart/pocketmic/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Raghart/pocketmic/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/Raghart/pocketmic?label=release)](https://github.com/Raghart/pocketmic/releases/latest)

Use an Android phone as a wireless microphone over the local WiFi network. The phone captures the audio and sends it to the PC, which plays it back.

<p align="center">
  <img src="mobile_emisor/assets/gifs/senderGif.gif" alt="PocketMic Animation" width="300">
</p>

## How does it work?

1. Tap search: the app broadcasts a UDP ping on port 5005 and the receiver replies with its IP.
2. The app captures the microphone and sends the audio packets to that IP.
3. The receiver plays the packets into VB-CABLE, through `CABLE Output` as the output.
4. If the receiver stops answering, the app stops sending and searches for it again.

```text
[ Phone mic ]
      │
      ▼
[ Flutter app ]        captures audio, splits it into 20 ms PCM packets
      │
      │  UDP :5005 over local WiFi
      ▼
[ Python receiver ]    keeps only complete 1920-byte packets, queues them
      │
      ▼
[ VB-CABLE ]           plays audio into the virtual CABLE Input device
      │
      ▼
[ Discord / OBS ]      reproduces the audio through CABLE Output as the microphone
```

## Architecture and design

For the shared protocol contract, the reasoning behind the main technical choices and the security trade-offs, see [`docs/architecture.md`](docs/architecture.md).

## Stack

The project is made up of two applications:

| Component | Platform | Role |
| --- | --- | --- |
| **Sender** | Android (Flutter/Dart) | Captures the microphone and sends the audio over a local network |
| **Receiver** | PC (Python 3.12 / Windows) | Receives the audio and plays it back |

### Main dependencies

| Component | Stack | Docs |
| --- | --- | --- |
| **Sender** | record, flutter_foreground_task, material_ui, google_fonts, flutter_animate, phosphor_flutter, lucide_icons_flutter, flutter_svg, siri_wave, lottie, flutter_native_splash, flutter_lints | [mobile_emisor/README.md](mobile_emisor/README.md) |
| **Receiver** | sounddevice, pystray, Pillow, PyInstaller | [receptor/README.md](receptor/README.md) |

UDP networking uses only the standard library (`dart:io` with `RawDatagramSocket` on the sender and `socket` on the receiver).

### System requirements

- **Windows PC** with **VB-CABLE** installed — the receiver only runs on Windows and plays into the virtual audio device. See [receiver requirements](receptor/README.md#requirements).
- **Android phone** running Android 7.0 (API 24) or newer with the sender app — see [sender requirements](mobile_emisor/README.md#requirements).
- **Local network** — both devices must be on the same WiFi network; the receiver uses UDP port `5005` and Windows Firewall must allow incoming connections ([firewall troubleshooting](receptor/README.md#troubleshooting-firewall-smartscreen)).
- **Python 3.12** — needed only to run the receiver from source, run its tests or build the `.exe`; the packaged `.exe` does not require Python.

## Quick start

**What you need:** a Windows PC, an Android phone, and both connected to the same WiFi network.

1. **Install VB-CABLE on the PC.** Download it from [VB-Audio](https://vb-audio.com/Cable/), run the installer as administrator and reboot. Details in [receiver requirements](receptor/README.md#requirements).

2. **Download and run the receiver.** Download [PocketMicReceptor.exe](https://github.com/Raghart/pocketmic/releases/download/v1.0.0/PocketMicReceptor.exe) and double-click it. It starts listening on port `5005` and stays in the Windows system tray; see [`receptor/README.md`](receptor/README.md) for the tray menu, log file and error dialogs.

3. **Install the sender on the phone.** Download [PocketMic.apk](https://github.com/Raghart/pocketmic/releases/download/v1.0.0/PocketMic.apk) and open it on the phone to install it. See [`mobile_emisor/README.md`](mobile_emisor/README.md) for permissions and usage.

4. **Connect.** With the receiver running and both devices on the same WiFi, open the app and tap the search button. The app finds the receiver on its own and shows it as connected; then tap the record button to start sending audio.
   
5. **Use it as a microphone.** In Discord, OBS, Zoom or any other app, select `CABLE Output` as the input device. To listen to it yourself, enable *Listen to this device* on that device in the Windows sound settings.

## Running the project locally

Each component is run from source following its own README. Start the receiver first on the same WiFi network, then the sender:

- **Sender (Android / Flutter):** see [`mobile_emisor/README.md`](mobile_emisor/README.md). The detailed development guide is in [`mobile_emisor/docs/development.md`](mobile_emisor/docs/development.md): toolchain requirements, dependencies, `flutter run`, tests and APK packaging.
- **Receiver (Windows / Python):** see [`receptor/README.md`](receptor/README.md): Python dependencies, running from source, tests, `.exe` packaging, log file and firewall troubleshooting.

## Repository Layout

```text
pocketmic/
├── mobile_emisor/        # Android sender: Flutter/Dart + Android project (Kotlin/Gradle)
├── receptor/             # Windows receiver: Python 3.12 (packaged with PyInstaller)
├── docs/                 # Architecture, design decisions and security notes
├── protocol.json         # Source of truth for the shared protocol contract
├── tools/                # Protocol generator and its tests
├── README.md             # General documentation and protocol contract
├── AGENTS.md             # Guide for agents/contributors
└── LICENSE               # Project license
```

[← Sender README](mobile_emisor/README.md) · [Receiver README →](receptor/README.md)

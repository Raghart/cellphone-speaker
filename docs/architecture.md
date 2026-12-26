# Architecture

This document explains how PocketMic is put together and why it is built this way. It covers the shared protocol between the sender and the receiver, the design decisions behind the main components and the security trade-offs of sending audio over the local network.

## Design decisions

- **Transport protocol: UDP.** It prioritizes low latency over reliability; losing the occasional packet is tolerated rather than introducing delays. It is implemented with `dart:io`'s `RawDatagramSocket` (no extra dependencies), repacketizing the PCM into fixed-size packets.

- **Always plays to VB-CABLE** (`CABLE Input`), because the goal of the project is to route the audio into another application as a virtual microphone. If VB-CABLE is not installed, disabled or cannot play audio, the receiver fails with an explicit error instead of using another output.

- **Network:** designed for local WiFi; sender and receiver must be on the same network.

- **Audio format:** signed 16-bit PCM, mono, 48 kHz, headerless. Each UDP datagram carries 20 ms of audio (1920 bytes). The receiver and the sender must respect this format.

- **System tray in the same executable:** the receiver itself shows a `pystray` icon while it runs (also when launched by Windows at startup) instead of adding a second process. The menu is the control surface: open the log, open the log folder or stop the receiver; stopping it closes both the reception and the tray icon.

- **Security: the audio travels unencrypted over UDP.** This is a deliberate decision, not an oversight. The goal is a trusted home network and the flow must remain *open the app and press a button*.
  - **Scope:** designed for trusted local networks; discovery and audio stay within the same WiFi.
  - **Trade-off:** encrypting the UDP transport adds pairing, key management and more room for error. For a local test, that usability cost weighs more than the risk of someone listening to the audio within the network itself.
  - **Recommendation:** on untrusted networks (public, shared or with strangers), use a mesh VPN such as WireGuard or Tailscale instead of carrying the audio in the clear.

## Shared protocol

The sender and receiver share the audio format, UDP port, probe packets and heartbeat timings. To prevent them from drifting apart, [`protocol.json`](../protocol.json) is the single source of truth. Two generated files expose those constants to each app:

- `receptor/protocol.py` (Python receiver)
- `mobile_emisor/lib/audio/audio_protocol.dart` (Dart sender)

Do not edit the generated files by hand. Change `protocol.json` and run from the repository root:

```bash
python tools/generate_protocol.py
```

The script uses only the Python standard library, validates the contract and derives `SAMPLE_WIDTH_BYTES` and `BYTES_PER_PACKET` (1920 bytes with the current format). Generated files are committed so both apps build without running the script. 

To verify they are in sync, run:

`python tools/generate_protocol.py --check`

[Back to the README →](../README.md#architecture-and-design)
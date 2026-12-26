# Mobile Sender

The sender is the phone half of PocketMic. It is an Android application written in Flutter/Dart that finds the Windows receiver on the local WiFi network by broadcasting a UDP probe, captures the phone's microphone, splits the audio into 20 ms PCM packets and sends them over UDP to the receiver's IP on port `5005`. While streaming it keeps a foreground notification active so the microphone continues to work with the screen off, and it reconnects on its own if the receiver stops answering.

While streaming, the sender also shows link metrics like latency, loss percentage and quality, that are calculated from the round trip of the ping heartbeat and shown in small boxes inside the panel while streaming. Latency is a one-way estimate (RTT/2) and loss is the percentage of unanswered pings, not of audio packets.

## Requirements

### System requirements

- **Android phone** with a microphone, running Android 7.0 (API 24) or newer.
- **Local network with the PC**: the phone and the receiver must be on the same WiFi network. The app broadcasts the probe on UDP port `5005` and sends the audio to the receiver; on guest, public or isolated networks discovery may be blocked.
- **Receiver running**: the Windows receiver ([`receptor/README.md`](../receptor/README.md)) must be running on the same network. Without a reply the sender does not connect.
- **Permissions**: microphone is required; notifications are optional. See [Permissions](#permissions).

## Quick start (user)

The Android APK can be downloaded from [Releases](https://github.com/Raghart/pocketmic/releases): [PocketMic.apk (v1.0.0)](https://github.com/Raghart/pocketmic/releases/download/v1.0.0/PocketMic.apk). Installing it on the phone does not require the Flutter SDK.

Before using the sender, start the Windows receiver on the same WiFi network (see [`receptor/README.md`](../receptor/README.md)).

1. **Install the app:** Download [PocketMic.apk](https://github.com/Raghart/pocketmic/releases/download/v1.0.0/PocketMic.apk) on the phone and open it. You may have to allow *Install unknown apps* for the browser or file manager you use.
2. **Open the app:** Grant the microphone permission when asked (required). On Android 13+ you may also allow notifications so the streaming foreground notification is visible.
3. Tap **Find a receiver**. The app broadcasts a probe on UDP port `5005` and waits for the receiver's reply. If it is found, the screen switches to the streaming panel.
4. **Record:** Tap the microphone button to start sending audio.
5. **Stop:** Tap the stop button to stop sending, or **Close connection** to forget the receiver.

If the receiver is not found, check that it is running, that both devices are on the same WiFi network and that Windows Firewall allows UDP port `5005` on private networks.

## Permissions

| Permission | Why it is needed |
| --- | --- |
| `RECORD_AUDIO` | Capture the phone's microphone (requested at runtime). |
| `INTERNET` | Send the discovery probe and the audio over UDP on your local network. |
| `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MICROPHONE` | Keep capturing with the screen off. |
| `POST_NOTIFICATIONS` | Show the streaming notification on Android 13+ (optional). |

All of them are declared in `android/app/src/main/AndroidManifest.xml`. The app does not send audio anywhere except to the receiver on your local network.

## Development

To build and run the sender yourself you need the Flutter SDK, the Android toolchain and an Android device. The full guide is in [`docs/development.md`](docs/development.md):

- [Development requirements](docs/development.md#development-requirements) — Dart/Flutter versions, Android SDK and JDK.
- [Flutter dependencies](docs/development.md#flutter-dependencies) — packages declared in `pubspec.yaml` and what each is used for.
- [Running the project](docs/development.md#running-the-project) — `flutter pub get`, `flutter devices` and `flutter run`.
- [Packaging (APK)](docs/development.md#packaging-apk) — how to build a release APK.

For contributing conventions and agent guidance, see [`AGENTS.md`](AGENTS.md).

## Project structure

```text
mobile_emisor/
├── lib/                  # Dart source of the app
├── android/              # Native Android project: manifest, permissions, Gradle and resources
├── assets/               # Bundled resources: WiFi Lottie animation, logo and splash images
├── design_samples/       # Figma mockup reference images (not bundled in the app)
├── test/                 # Dart unit tests (packetizer, level, metrics, heartbeat, time and error mapping)
├── pubspec.yaml          # Dependencies, assets and native splash configuration
├── analysis_options.yaml # flutter_lints rules
└── AGENTS.md             # Guide for agents/contributors working on the sender
```

Generated folders such as `build/` and `.dart_tool/` are not edited by hand.

## Credits

The look of the sender was built on free, open-source material:

- [Google Fonts](https://fonts.google.com/): Space Grotesk, Barlow Condensed and Manrope.
- [Phosphor Icons](https://phosphoricons.com/) and [Lucide](https://lucide.dev/) for the iconography.
- The *WiFi Connecting* [Lottie animation](https://lottiefiles.com/free-animation/wifi-connecting-8oUZrAjfbS) in [`assets/animations/`](assets/animations/), by [Bhargav Savaliya](https://lottiefiles.com/bhargavsbg), under the [Lottie Simple License](https://lottiefiles.com/page/license).
- [`siri_wave`](https://pub.dev/packages/siri_wave) for the audio wave, [`flutter_animate`](https://pub.dev/packages/flutter_animate) for the transitions and [`flutter_svg`](https://pub.dev/packages/flutter_svg) for the vectors.

## License

The project is licensed under the MIT License. See [`LICENSE`](../LICENSE).

Third-party assets keep their own licenses; see [Credits](#credits).

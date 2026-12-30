<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.zh.md">中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/version-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**Stream any Windows PC audio directly to your phone, tablet, or secondary device browser over Wi-Fi — with ultra-low latency, QR code pairing, and zero mobile apps to install.**

[Changelog](CHANGELOG.md) • [Contributing](CONTRIBUTING.md) • [Releases](https://github.com/Semiror78/AudioShare/releases)

---

## Features

- **Direct Windows WASAPI Loopback Capture**: Captures clean digital audio directly from any active playback endpoint (speakers, headphones, USB DAC, HDMI monitor) — no virtual audio cables or microphone bleed.
- **Hot-Switchable Audio Device & Quality**: Switch output devices or codecs on the fly without stopping the stream or disconnecting listeners.
- **Ultra-Low Latency Architecture**:
  - Windows High-Resolution Waitable Timer (`~2 ms` wakeup precision) + `20 ms` WASAPI buffer + elevated `THREAD_PRIORITY_HIGHEST`.
  - `TCP_NODELAY` WebSocket transport with per-client bounded queues (`drop-oldest`) so slow clients never stall other listeners or accumulate lag.
  - Dual Web Audio player: `AudioWorklet` circular ring buffer (HTTPS / `localhost`) + drift-compensated Web Audio scheduler (LAN HTTP), with 4 selectable latency profiles (`~20 ms`, `~35 ms`, `~65 ms`, `~120 ms`).
- **3 Zero-Latency Stream Modes**:
  - `Lossless Stereo (PCM 16-bit)` — bit-accurate studio quality.
  - `Low Bandwidth Stereo (µ-law 8-bit)` — 2× lower Wi-Fi traffic with 0 ms algorithmic latency.
  - `Mono (PCM 16-bit)` — half bandwidth with uncompressed speech/game clarity.
- **6 Built-In Languages (Instant Live Switch)**: English, Русский, Українська, Español, 日本語, 中文 (auto-detects Windows UI language on first launch).
- **QR Code & PIN Security**: Built-in dependency-free QR code generator (with PNG export) plus optional 4-digit PIN protection (embedded automatically into the QR link for effortless camera scan).
- **Minimalist Desktop & Mobile UI**:
  - **Desktop (PyQt6)**: Segmented L/R stereo dBFS VU meter with peak hold, mute button, connected clients & live bitrate monitor, system tray minimization, auto-saved settings.
  - **Mobile Web Player**: Clean flat dark UI, real-time RTT + buffer latency telemetry, Spectrum/Waveform visualizer, 200% volume boost, iOS `AudioSession` support, Screen Wake Lock, and fallback `/stream.wav` compatibility mode.

---

## Quick Start

### Option 1: Standalone Windows `.exe` (No Python Required)
1. Download `AudioShare-v1.0.0-Windows-x64.zip` from **[Releases](https://github.com/Semiror78/AudioShare/releases)**.
2. Extract it anywhere and launch `AudioShare.exe`.
3. Select your playback device (speakers or headphones) and click **Start Stream**.
4. Scan the QR code with your phone camera (on the same Wi-Fi network) and tap **Play**.

### Option 2: Run from Source
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
Or double-click **`run.bat`** on Windows.

---

## Latency Pipeline

| Stage | Optimization |
|---|---|
| **WASAPI Capture** | `20 ms` loopback buffer + packet drain loop + `THREAD_PRIORITY_HIGHEST` |
| **Wake Timer** | `CreateWaitableTimerExW` (`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`, ~2 ms vs default 15.6 ms `Sleep`) |
| **Encoding** | Vectorized NumPy `int16` PCM / ITU-T G.711 µ-law LUT (0 ms algorithmic delay) |
| **Network** | `TCP_NODELAY = 1`, `compress=False`, 12-byte binary header, per-client `maxsize=4` drop-oldest queue |
| **Browser Playback** | `AudioWorklet` ring buffer / drift-compensated Web Audio (`0.995–1.006x` micro-resync) |

---

## Troubleshooting

- **Phone cannot open `http://192.168.x.x:8080`**:
  - Ensure PC and phone are connected to the same Wi-Fi / LAN subnet.
  - Check the selected adapter in **Network Adapter** — avoid VPN or virtual adapters (`Radmin`, `AmneziaVPN`, `Hyper-V`, `WSL`).
  - Allow `AudioShare.exe` / `python.exe` through **Windows Defender Firewall** on Private networks, or allow inbound TCP on port `8080`.
  - Disable **AP Isolation / Client Isolation** in your Wi-Fi router if enabled.
- **No sound on iPhone / iPad**:
  - Tap the central **Play** button manually (mobile browsers require a user tap to unlock Web Audio).
  - The web player sets `navigator.audioSession.type = 'playback'`, so audio plays even when the hardware silent switch is active on modern iOS.
- **Audio crackles on weak Wi-Fi**:
  - Switch **Latency Profile** on the phone to **Balanced (~65ms)** or **Stable (~120ms)**, or switch PC **Stream Quality** to **Low Bandwidth Stereo (µ-law 8-bit)**.

---

## Building Standalone `.exe` & Running Tests

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## License

Licensed under the [MIT License](LICENSE) — By [Semiror_78](https://semiror78.ru).

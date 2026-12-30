# Changelog

All notable changes to **AudioShare** are documented in this file.

## [1.0.0] - 2026-12-30

### First Public Release
- **Direct Windows WASAPI Loopback Capture**: Captures clean digital audio directly from any active playback device (`speakers`, `headphones`, `USB DAC`, `HDMI`) with `20 ms` WASAPI buffer, dense packet drain loop, elevated `THREAD_PRIORITY_HIGHEST`, and Windows High-Resolution Waitable Timer (`CreateWaitableTimerExW`, ~2 ms).
- **3 Zero-Latency Audio Modes**:
  - `Lossless Stereo (PCM 16-bit)`
  - `Low Bandwidth Stereo (µ-law 8-bit)` using precomputed NumPy LUTs (2× lower Wi-Fi traffic, 0 ms algorithmic latency)
  - `Mono (PCM 16-bit)`
- **High-Performance WebSocket Server**: `TCP_NODELAY`, disabled binary compression, 12-byte binary frame headers, bounded per-client queues (`drop-oldest`), RTT `ping`/`pong` telemetry, optional 4-digit PIN protection, User-Agent device labeling, bitrate monitoring, synchronous port-busy detection, and `/stream.wav` legacy compatibility endpoint.
- **Mobile Web Player**: Minimalist dark UI with dual audio engines (`AudioWorklet` circular ring buffer for secure contexts and drift-compensated Web Audio scheduler for LAN HTTP), 4 selectable latency profiles (`Ultra-Low`, `Low`, `Balanced`, `Stable`), Spectrum/Waveform visualizer, 200% volume boost, iOS `AudioSession`, `MediaSession`, and Screen Wake Lock.
- **Minimalist Desktop UI (PyQt6)**: Flat monochrome studio interface with hot-switchable audio output & quality, segmented dBFS `StereoVUMeter` with peak hold, mute button, built-in QR code pairing & PNG export, system tray controls, and persistent `config.json`.
- **6 Built-In Languages**: Full live-switchable Desktop & Web localization in English (`en`), Russian (`ru`), Ukrainian (`uk`), Spanish (`es`), Japanese (`ja`), and Chinese (`zh`), with automatic Windows UI language detection.
- **Standalone Windows Release**: Portable single-file `AudioShare.exe` packaged via PyInstaller with `--self-test` verification mode.

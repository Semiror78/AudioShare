<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ja.md">日本語</a> ·
  <strong>中文</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/平台-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/版本-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/协议-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**通过 Wi-Fi 将任意 Windows 电脑系统声音实时传输到手机、平板或其它设备浏览器 —— 超低延迟、二维码直连、手机端无需安装任何 App。**

[更新日志 (CHANGELOG)](CHANGELOG.md) • [参与贡献](CONTRIBUTING.md) • [发布版本 (Releases)](https://github.com/Semiror78/AudioShare/releases)

---

## 核心特性

- **Windows WASAPI Loopback 原生捕获**: 直接从任意播放设备（扬声器、耳机、USB 声卡、HDMI 显示器）捕获纯净数字音频，无需虚拟声卡，绝无麦克风回音。
- **推流中热切换**: 无需停止推流或断开听众连接，即可随时切换输出设备或音质编码模式。
- **超低延迟流水线**:
  - Windows 高精度等待定时器（`~2 ms` 唤醒精度）+ `20 ms` WASAPI 缓冲区 + `THREAD_PRIORITY_HIGHEST` 线程优先级。
  - `TCP_NODELAY` WebSocket 传输 + 客户端独立有界队列（满时丢弃最旧帧），弱网设备绝不会拖慢其他听众或累积延迟。
  - 浏览器双音频引擎：`AudioWorklet` 环形缓冲区（HTTPS / `localhost`）+ 带漂移补偿的 Web Audio 调度器（局域网 HTTP），支持 4 档延迟预设（`~20ms`、`~35ms`、`~65ms`、`~120ms`）。
- **3 种零算法延迟模式**:
  - `无损立体声 (PCM 16-bit)` — 原音无损传输。
  - `省流量立体声 (µ-law 8-bit)` — 零编码延迟，Wi-Fi 流量减半。
  - `单声道 (PCM 16-bit)` — 未压缩单声道，带宽减半。
- **内置 6 种语言（实时无缝切换）**: English、Русский、Українська、Español、日本語、中文（首次启动自动识别 Windows 系统语言）。
- **二维码配对与 PIN 码保护**: 内置零依赖二维码生成器（支持导出 PNG）及可选 4 位数字 PIN 保护（扫码自动带入密码）。
- **极简桌面端与移动端播放器**:
  - **桌面端 (PyQt6)**: L/R 分段式 dBFS 立体声电平表（带峰值保持）、静音开关、在线设备与实时码率监控、最小化至系统托盘、配置自动保存。
  - **移动端网页播放器**: 极简暗色界面、实时 RTT + 缓冲延迟监控、频谱/波形可视化、最高 200% 音量增益、支持 iOS `AudioSession`、屏幕常亮 Wake Lock 与 `/stream.wav` 兼容模式。

---

## 快速开始

### 方式一：独立绿色 `.exe`（无需安装 Python）
1. 前往 **[Releases](https://github.com/Semiror78/AudioShare/releases)** 下载 `AudioShare-v1.0.0-Windows-x64.zip`。
2. 解压到任意文件夹并运行 `AudioShare.exe`。
3. 选择你的扬声器或耳机设备，点击 **开始推流**。
4. 确保手机与电脑处于同一 Wi-Fi，使用相机扫描二维码并点击播放按钮即可收听。

### 方式二：从源码运行
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
或在 Windows 下直接双击 **`run.bat`**。

---

## 延迟优化架构

| 阶段 | 优化方案 |
|---|---|
| **WASAPI 捕获** | `20 ms` 回环缓冲区 + 循环排空就绪包 + `THREAD_PRIORITY_HIGHEST` |
| **唤醒定时器** | `CreateWaitableTimerExW`（`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`，~2 ms 对比默认 15.6 ms） |
| **音频编码** | NumPy 向量化 `int16` PCM / ITU-T G.711 µ-law 查找表（0 ms 算法延迟） |
| **网络传输** | `TCP_NODELAY = 1`、关闭二进制压缩、12 字节帧头、`maxsize=4` 丢弃旧帧队列 |
| **浏览器播放** | `AudioWorklet` 环形缓冲 / `0.995–1.006x` 自动微调防漂移 |

---

## 常见问题

- **手机无法打开 `http://192.168.x.x:8080`**:
  - 确保电脑与手机连接在同一台路由器的 Wi-Fi / 局域网中。
  - 检查 **“网络适配器”** 中选中的是否为局域网 IP（如 `192.168.x.x`），避开 VPN 或虚拟网卡（`Radmin`、`AmneziaVPN`、`Hyper-V`、`WSL`）。
  - 在 **Windows 防火墙** 的专用网络中放行 `AudioShare.exe` / `python.exe`，或放行入站 TCP `8080` 端口。
  - 如路由器开启了 **AP 隔离 / 客户端隔离**，请将其关闭。
- **iPhone / Android 无声音或卡顿**:
  - 手机浏览器需手动点击一次中间的播放按钮以解锁音频上下文。
  - 若 Wi-Fi 信号较弱导致杂音，可在手机端将延迟模式切换为 **“均衡 (~65ms)”** 或 **“稳定 (~120ms)”**，或在电脑端开启 **“省流量立体声 (µ-law 8-bit)”**。

---

## 打包 `.exe` 与运行测试

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## 开源协议

基于 [MIT License](LICENSE) 开源 — By [Semiror_78](https://semiror78.ru).

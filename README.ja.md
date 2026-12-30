<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.es.md">Español</a> ·
  <strong>日本語</strong> ·
  <a href="README.zh.md">中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/version-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**Windows PC のシステム音声を Wi-Fi 経由でスマートフォンやタブレットのブラウザへ直接ストリーミング — 超低遅延・QRコード接続・スマホアプリ不要。**

[変更履歴 (CHANGELOG)](CHANGELOG.md) • [コントリビュート](CONTRIBUTING.md) • [リリース](https://github.com/Semiror78/AudioShare/releases)

---

## 主な機能

- **Windows WASAPI ループバック直接キャプチャ**: 再生中のデバイス（スピーカー、ヘッドホン、USB DAC、HDMI モニター）からデジタル音声を直接取得。仮想オーディオケーブルやマイクの混入は一切ありません。
- **配信中のホットスイッチ**: ストリームを停止したり接続中の端末を切断したりせずに、出力デバイスや音質モードをリアルタイムで切り替えられます。
- **超低遅延パイプライン**:
  - Windows 高精度ウェイトタイマー（`~2 ms` 精度）＋ `20 ms` WASAPI バッファ ＋ `THREAD_PRIORITY_HIGHEST` スレッド優先度。
  - `TCP_NODELAY` 有効の WebSocket と端末ごとの上限付きキュー（`drop-oldest`）により、低速な端末が他を遅延させたりラグが蓄積したりしません。
  - デュアル Web Audio エンジン：セキュア環境向け `AudioWorklet` リングバッファ ＋ LAN HTTP 向けドリフト補正付きスケジューラ（`~20ms` / `~35ms` / `~65ms` / `~120ms` の4プロファイル）。
- **遅延ゼロの3つの配信モード**:
  - `ロスレス ステレオ (PCM 16-bit)` — 原音そのままの高音質。
  - `省帯域ステレオ (µ-law 8-bit)` — アルゴリズム遅延 0 ms で Wi-Fi 通信量を半減。
  - `モノラル (PCM 16-bit)` — 非圧縮で通信量を半減。
- **6言語対応（リアルタイム切替）**: English, Русский, Українська, Español, 日本語, 中文（初回起動時に Windows の表示言語を自動検出）。
- **QRコード & PIN 保護**: 外部ライブラリ不要の QR 生成（PNG 保存対応）と、4桁の PIN コード保護（QR リンクへ自動埋め込み）。
- **ミニマルな PC アプリ & モバイル Web プレーヤー**:
  - **PC 側 (PyQt6)**: ピークホールド付き L/R セグメント式 dBFS ステレオ VU メーター、ミュートボタン、視聴中デバイス＆ビットレート表示、システムトレイ常駐、設定自動保存。
  - **スマホ側**: マットなダーク UI、実測遅延（`RTT + バッファ`）表示、スペクトラム/波形ビジュアライザー、最大 200% 音量ブースト、iOS `AudioSession`・Wake Lock・`/stream.wav` 互換モード対応。

---

## クイックスタート

### 方法 1: 単体 `.exe` 版（Python 不要）
1. **[Releases](https://github.com/Semiror78/AudioShare/releases)** から `AudioShare-v1.0.0-Windows-x64.zip` をダウンロードします。
2. 任意のフォルダに展開し、`AudioShare.exe` を起動します。
3. 出力デバイスを選択し、**「配信を開始」** をクリックします。
4. 同じ Wi-Fi に接続されたスマホのカメラで QR コードを読み取り、再生ボタンを押します。

### 方法 2: ソースコードから実行
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
または Windows で **`run.bat`** をダブルクリックします。

---

## 遅延最適化の仕組み

| 段階 | 最適化 |
|---|---|
| **WASAPI キャプチャ** | `20 ms` バッファ ＋ 連続パケットドレイン ＋ `THREAD_PRIORITY_HIGHEST` |
| **ウェイトタイマー** | `CreateWaitableTimerExW`（`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION` 約 2 ms） |
| **エンコード** | ベクトル化 NumPy `int16` PCM / ITU-T G.711 µ-law LUT（遅延 0 ms） |
| **ネットワーク** | `TCP_NODELAY = 1`, `compress=False`, 12バイトヘッダ, `maxsize=4` キュー |
| **ブラウザ再生** | `AudioWorklet` リングバッファ / `0.995–1.006x` ドリフト自動補正 |

---

## トラブルシューティング

- **スマホから `http://192.168.x.x:8080` を開けない**:
  - PC とスマホが同じ Wi-Fi / LAN ネットワークにあることを確認してください。
  - **「ネットワークアダプター」** で VPN（`Radmin`, `AmneziaVPN`, `Hyper-V`, `WSL`）ではなくローカル IP（`192.168.x.x`）が選ばれているか確認してください。
  - **Windows Defender ファイアウォール**（プライベートネットワーク）で `AudioShare.exe` / `python.exe` を許可するか、TCP ポート `8080` を開放してください。
  - ルーターの「AP 分離 / プライバシーセパレータ」機能がオフになっているか確認してください。
- **iPhone / Android で音が出ない・途切れる**:
  - モバイルブラウザの仕様上、中央の再生ボタンを一度手動でタップする必要があります。
  - Wi-Fi が不安定な場合は、スマホ側の遅延プロファイルを **「標準 (~65ms)」** または **「安定 (~120ms)」** に変更するか、PC 側を **「省帯域ステレオ (µ-law 8-bit)」** にしてください。

---

## `.exe` ビルドとテスト実行

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## ライセンス

[MIT License](LICENSE) — By [Semiror_78](https://semiror78.ru).

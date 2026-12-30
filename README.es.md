<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.uk.md">Українська</a> ·
  <strong>Español</strong> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.zh.md">中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/plataforma-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/versi%C3%B3n-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/licencia-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**Transmite cualquier audio de tu PC con Windows directamente al navegador de tu teléfono, tablet u otro dispositivo por Wi-Fi — con latencia ultrabaja, emparejamiento por código QR y sin instalar aplicaciones móviles.**

[Historial de cambios](CHANGELOG.md) • [Contribuir](CONTRIBUTING.md) • [Lanzamientos](https://github.com/Semiror78/AudioShare/releases)

---

## Características

- **Captura directa por Windows WASAPI Loopback**: Captura audio digital limpio directamente desde cualquier dispositivo de salida activo (altavoces, auriculares, DAC USB, monitor HDMI) sin cables virtuales ni eco de micrófono.
- **Cambio en caliente de dispositivo y calidad**: Cambia la salida de audio o el códec al instante sin detener la transmisión ni desconectar a los oyentes.
- **Arquitectura de latencia ultrabaja**:
  - Temporizador de alta resolución de Windows (`~2 ms`) + búfer WASAPI de `20 ms` + prioridad elevada del hilo (`THREAD_PRIORITY_HIGHEST`).
  - WebSocket con `TCP_NODELAY` y colas acotadas por cliente (`drop-oldest`) para que un cliente lento nunca frene a los demás ni acumule retraso.
  - Doble motor Web Audio: búfer circular `AudioWorklet` (HTTPS / `localhost`) y planificador Web Audio con compensación de deriva (HTTP en LAN), con 4 perfiles de latencia (`~20 ms`, `~35 ms`, `~65 ms`, `~120 ms`).
- **3 modos de transmisión sin latencia de codificación**:
  - `Estéreo sin pérdida (PCM 16 bits)` — calidad de estudio bit a bit.
  - `Bajo ancho de banda (µ-law 8 bits)` — la mitad de tráfico Wi-Fi con 0 ms de latencia algorítmica.
  - `Mono (PCM 16 bits)` — mitad de ancho de banda sin compresión.
- **6 idiomas integrados (cambio instantáneo)**: English, Русский, Українська, Español, 日本語, 中文 (detección automática del idioma de Windows en el primer inicio).
- **Código QR y protección con PIN**: Generador QR integrado sin dependencias externas (con exportación PNG) y protección opcional con PIN de 4 dígitos (incrustado automáticamente en el QR).
- **Interfaz minimalista de escritorio y reproductor móvil**:
  - **Escritorio (PyQt6)**: Medidor VU estéreo L/R segmentado en dBFS con retención de picos, botón Silenciar, monitor de oyentes y tráfico (`kbps`), minimización a la bandeja del sistema y guardado automático en `config.json`.
  - **Reproductor web móvil**: Diseño oscuro plano, medición en tiempo real de latencia (`RTT + búfer`), visualizador (Barras / Onda), refuerzo de volumen hasta 200%, soporte `AudioSession` en iOS, `WakeLock` y modo compatible `/stream.wav`.

---

## Inicio rápido

### Opción 1: Ejecutable independiente `.exe` (sin Python)
1. Descarga `AudioShare-v1.0.0-Windows-x64.zip` desde **[Releases](https://github.com/Semiror78/AudioShare/releases)**.
2. Descomprímelo en cualquier carpeta y ejecuta `AudioShare.exe`.
3. Elige tus altavoces o auriculares y pulsa **Iniciar transmisión**.
4. Escanea el código QR con la cámara de tu teléfono (en la misma red Wi-Fi) y pulsa **Play**.

### Opción 2: Ejecutar desde el código fuente
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
O haz doble clic en **`run.bat`** en Windows.

---

## Tubería de latencia

| Etapa | Optimización |
|---|---|
| **Captura WASAPI** | Búfer loopback de `20 ms` + vaciado continuo de paquetes + `THREAD_PRIORITY_HIGHEST` |
| **Temporizador** | `CreateWaitableTimerExW` (`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`, ~2 ms frente a 15.6 ms por defecto) |
| **Codificación** | NumPy vectorizado `int16` PCM / tabla LUT ITU-T G.711 µ-law (0 ms de retardo) |
| **Red** | `TCP_NODELAY = 1`, `compress=False`, cabecera binaria de 12 bytes, cola `maxsize=4` (drop-oldest) |
| **Navegador** | Búfer circular `AudioWorklet` / Web Audio con ajuste fino `0.995–1.006x` |

---

## Solución de problemas

- **El teléfono no abre `http://192.168.x.x:8080`**:
  - Comprueba que el PC y el móvil están en la misma red Wi-Fi / LAN.
  - Verifica que el adaptador elegido sea tu IP local (`192.168.x.x`) y no una VPN (`Radmin`, `AmneziaVPN`, `Hyper-V`, `WSL`).
  - Permite `AudioShare.exe` / `python.exe` en el **Firewall de Windows Defender** (red privada) o abre el puerto TCP `8080`.
  - Desactiva el **Aislamiento de clientes (AP Isolation)** en el router si está activado.
- **Sin sonido en iPhone / iPad**:
  - Pulsa manualmente el botón central **Play** (los navegadores móviles exigen un toque para desbloquear Web Audio).
  - Si hay cortes en Wi-Fi débil, selecciona **Equilibrada (~65 ms)** o **Estable (~120 ms)** en el móvil, o usa **Bajo ancho de banda (µ-law 8 bits)** en el PC.

---

## Compilar `.exe` y ejecutar pruebas

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE) — By [Semiror_78](https://semiror78.ru).

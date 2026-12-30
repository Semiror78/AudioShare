<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <strong>Русский</strong> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.zh.md">中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/платформа-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/версия-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/лицензия-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**Стриминг системного звука Windows ПК в браузер телефона или другого устройства по Wi-Fi — со сверхнизкой задержкой, подключением по QR-коду и без установки приложений на смартфон.**

[История изменений](CHANGELOG.md) • [Участие в разработке](CONTRIBUTING.md) • [Релизы](https://github.com/Semiror78/AudioShare/releases)

---

## Возможности

- **Прямой захват Windows WASAPI Loopback**: захватывает чистый цифровой звук с любого выбранного устройства вывода (динамики, наушники, USB-ЦАП, монитор по HDMI) — без виртуальных кабелей и микрофонного эха.
- **Переключение на лету**: можно менять устройство вывода или режим качества прямо во время трансляции без перезапуска сервера.
- **Сверхнизкая задержка**:
  - Высокоточный таймер Windows (`CreateWaitableTimerExW`, ~2 мс вместо стандартного тика 15.6 мс), буфер WASAPI `20 мс` и повышенный приоритет потока захвата.
  - `TCP_NODELAY` на WebSocket + индивидуальные ограниченные очереди на клиента (отбрасывание старых пакетов при лаге Wi-Fi, без накопления задержки).
  - Двойной движок в браузере: `AudioWorklet` с кольцевым буфером (HTTPS / `localhost`) и планировщик Web Audio с компенсацией дрейфа (HTTP в локальной сети) + 4 профиля задержки (`~20 мс`, `~35 мс`, `~65 мс`, `~120 мс`).
- **3 режима качества (0 мс задержки кодирования)**:
  - `Стерео без потерь (PCM 16-бит)` — оригинальное качество.
  - `Экономия Wi-Fi (µ-law 8-бит)` — вдвое меньше сетевого трафика без потери плавности.
  - `Моно (PCM 16-бит)` — вдвое меньше трафика в моно-режиме.
- **6 языков интерфейса с мгновенным переключением**: English, Русский, Українська, Español, 日本語, 中文 (автоопределение языка Windows при первом запуске).
- **QR-код и защита PIN-кодом**: встроенный автономный генератор QR-кодов (с сохранением в PNG) и опциональный 4-значный PIN-код (автоматически вшивается в QR-код для быстрого сканирования).
- **Минималистичный интерфейс ПК и мобильный плеер**:
  - **На ПК (PyQt6)**: сегментированный стерео VU-метр **L / R** в дБ (dBFS) с пик-холдом, кнопка Mute, счётчик слушателей и трафика (`kbps`), сворачивание в системный трей, автосохранение настроек.
  - **На телефоне**: тёмный минималистичный интерфейс, реальный замер задержки (`RTT + буфер`), визуализатор (Спектр / Волна), усиление громкости до 200%, поддержка iOS `AudioSession`, Wake Lock от засыпания и резервный режим `/stream.wav`.

---

## Быстрый старт

### Вариант 1: Готовый `.exe` (без установки Python)
1. Скачайте архив `AudioShare-v1.0.0-Windows-x64.zip` из раздела **[Releases](https://github.com/Semiror78/AudioShare/releases)**.
2. Распакуйте в любую папку и запустите `AudioShare.exe`.
3. Выберите динамики/наушники и нажмите **«Начать стрим»**.
4. Наведите камеру телефона на **QR-код** (ПК и телефон должны быть в одной сети Wi-Fi) и нажмите **Play**.

### Вариант 2: Запуск из исходного кода
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
Или просто запустите **`run.bat`**.

---

## Конвейер задержки

| Этап | Оптимизация |
|---|---|
| **Захват WASAPI** | Буфер loopback `20 мс` + цикл вычитки всех пакетов + `THREAD_PRIORITY_HIGHEST` |
| **Таймер сна** | `CreateWaitableTimerExW` (`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`, ~2 мс вместо 15.6 мс `Sleep`) |
| **Кодирование** | Векторизованный NumPy `int16` PCM / LUT ITU-T G.711 µ-law (алгоритмическая задержка 0 мс) |
| **Сеть** | `TCP_NODELAY = 1`, `compress=False`, 12-байтный бинарный заголовок, очередь `maxsize=4` (drop-oldest) |
| **Браузер** | Кольцевой буфер `AudioWorklet` / планировщик Web Audio с микрокоррекцией `0.995–1.006x` |

---

## Решение проблем

- **Телефон не открывает ссылку `http://192.168.x.x:8080`**:
  - Проверьте, что компьютер и телефон подключены к одному роутеру / локальной сети.
  - Убедитесь, что в поле **«Сетевой адаптер»** выбран локальный IP (`192.168.x.x`), а не VPN (`Radmin`, `AmneziaVPN`, `WireGuard`, `Hyper-V`).
  - Разрешите `AudioShare.exe` / `python.exe` в **Брандмауэре Windows** для частной сети или откройте входящий TCP-порт `8080`.
  - Отключите на роутере настройку **AP Isolation / Изоляция клиентов**, если она активна.
- **Нет звука на iPhone / iPad**:
  - Нажмите центральную кнопку **Play** вручную (мобильные браузеры требуют нажатия пользователя для запуска аудио).
  - Плеер устанавливает `navigator.audioSession.type = 'playback'`, поэтому на современном iOS звук работает даже в беззвучном режиме.
- **Прерывания звука при слабом Wi-Fi**:
  - Выберите на телефоне профиль **«Баланс (~65 мс)»** или **«Стабильная (~120 мс)»**, либо переключите **«Качество потока»** на ПК в режим **«Экономия Wi-Fi (µ-law 8-бит)»**.

---

## Сборка `.exe` и тесты

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## Лицензия

Проект распространяется под лицензией [MIT](LICENSE) — By [Semiror_78](https://semiror78.ru).

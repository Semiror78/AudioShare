<p align="center">
  <img src="assets/banner.svg" alt="AudioShare Banner" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>Українська</strong> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.zh.md">中文</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/платформа-Windows%2010%20%2F%2011-18181B?style=flat-square&labelColor=0A0A0B" alt="Platform">
  <img src="https://img.shields.io/badge/python-3.10%2B-18181B?style=flat-square&labelColor=0A0A0B" alt="Python">
  <img src="https://img.shields.io/badge/версія-1.0.0-10B981?style=flat-square&labelColor=0A0A0B" alt="Version">
  <img src="https://img.shields.io/badge/ліцензія-MIT-18181B?style=flat-square&labelColor=0A0A0B" alt="License">
</p>

# AudioShare

**Трансляція системного звуку Windows ПК у браузер телефона або іншого пристрою через Wi-Fi — із наднизькою затримкою, підключенням за QR-кодом і без встановлення додатків на смартфон.**

[Історія змін](CHANGELOG.md) • [Участь у розробці](CONTRIBUTING.md) • [Релізи](https://github.com/Semiror78/AudioShare/releases)

---

## Можливості

- **Пряме захоплення Windows WASAPI Loopback**: захоплює чистий цифровий звук із будь-якого обраного пристрою виводу (динаміки, навушники, USB-ЦАП, монітор через HDMI) — без віртуальних кабелів і мікрофонного відлуння.
- **Перемикання на льоту**: можна змінювати пристрій виводу або режим якості безпосередньо під час трансляції без перезапуску сервера.
- **Наднизька затримка**:
  - Високоточний таймер Windows (`CreateWaitableTimerExW`, ~2 мс замість стандартного тіка 15.6 мс), буфер WASAPI `20 мс` та підвищений пріоритет потоку захоплення.
  - `TCP_NODELAY` на WebSocket + індивідуальні обмежені черги для кожного клієнта (відкидання старих пакетів при коливаннях Wi-Fi, без накопичення затримки).
  - Подвійний рушій у браузері: `AudioWorklet` із кільцевим буфером (HTTPS / `localhost`) та планувальник Web Audio з компенсацією дрейфу (HTTP у локальній мережі) + 4 профілі затримки (`~20 мс`, `~35 мс`, `~65 мс`, `~120 мс`).
- **3 режими якості (0 мс затримки кодування)**:
  - `Стерео без втрат (PCM 16-біт)` — оригінальна якість.
  - `Економія Wi-Fi (µ-law 8-біт)` — удвічі менше мережевого трафіку без втрати плавності.
  - `Моно (PCM 16-біт)` — удвічі менше трафіку в моно-режимі.
- **6 мов інтерфейсу з миттєвим перемиканням**: English, Русский, Українська, Español, 日本語, 中文 (автовизначення мови Windows при першому запуску).
- **QR-код та захист PIN-кодом**: вбудований автономний генератор QR-кодів (зі збереженням у PNG) та опціональний 4-значний PIN-код (автоматично вшивається в QR-код для швидкого сканування).
- **Мінімалістичний інтерфейс ПК і мобільний плеєр**:
  - **На ПК (PyQt6)**: сегментований стерео VU-метр **L / R** у дБ (dBFS) із пік-холдом, кнопка Mute, лічильник слухачів і трафіку (`kbps`), згортання у системний трей, автозбереження налаштувань.
  - **На телефоні**: темний мінімалістичний інтерфейс, реальне вимірювання затримки (`RTT + буфер`), візуалізатор (Спектр / Хвиля), підсилення гучності до 200%, підтримка iOS `AudioSession`, Wake Lock від засинання та резервний режим `/stream.wav`.

---

## Швидкий старт

### Варіант 1: Готовий `.exe` (без встановлення Python)
1. Завантажте архів `AudioShare-v1.0.0-Windows-x64.zip` із розділу **[Releases](https://github.com/Semiror78/AudioShare/releases)**.
2. Розпакуйте у будь-яку теку та запустіть `AudioShare.exe`.
3. Оберіть динаміки/навушники й натисніть **«Почати стрім»**.
4. Наведіть камеру телефона на **QR-код** (ПК і телефон мають бути в одній мережі Wi-Fi) та натисніть **Play**.

### Варіант 2: Запуск із вихідного коду
```bash
git clone https://github.com/Semiror78/AudioShare.git
cd AudioShare
pip install -r requirements.txt
python main.py
```
Або просто запустіть **`run.bat`**.

---

## Конвеєр затримки

| Етап | Оптимізація |
|---|---|
| **Захоплення WASAPI** | Буфер loopback `20 мс` + цикл вичитування всіх пакетів + `THREAD_PRIORITY_HIGHEST` |
| **Таймер сну** | `CreateWaitableTimerExW` (`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`, ~2 мс замість 15.6 мс `Sleep`) |
| **Кодування** | Векторизований NumPy `int16` PCM / LUT ITU-T G.711 µ-law (алгоритмічна затримка 0 мс) |
| **Мережа** | `TCP_NODELAY = 1`, `compress=False`, 12-байтний бінарний заголовок, черга `maxsize=4` (drop-oldest) |
| **Браузер** | Кільцевий буфер `AudioWorklet` / планувальник Web Audio з мікрокорекцією `0.995–1.006x` |

---

## Вирішення проблем

- **Телефон не відкриває посилання `http://192.168.x.x:8080`**:
  - Перевірте, що комп'ютер і телефон підключені до одного роутера / локальної мережі.
  - Переконайтеся, що в полі **«Мережевий адаптер»** обрано локальний IP (`192.168.x.x`), а не VPN (`Radmin`, `AmneziaVPN`, `WireGuard`, `Hyper-V`).
  - Дозвольте `AudioShare.exe` / `python.exe` у **Брандмауері Windows** для приватної мережі або відкрийте вхідний TCP-порт `8080`.
  - Вимкніть на роутері параметр **AP Isolation / Ізоляція клієнтів**, якщо він увімкнений.
- **Немає звуку на iPhone / iPad**:
  - Натисніть центральну кнопку **Play** вручну (мобільні браузери вимагають натискання користувача для запуску аудіо).
  - Плеєр встановлює `navigator.audioSession.type = 'playback'`, тому на сучасному iOS звук працює навіть у беззвучному режимі.
- **Переривання звуку при слабкому Wi-Fi**:
  - Оберіть на телефоні профіль **«Баланс (~65 мс)»** або **«Стабільна (~120 мс)»**, або перемкніть **«Якість потоку»** на ПК у режим **«Економія Wi-Fi (µ-law 8-біт)»**.

---

## Збірка `.exe` і тести

```bash
python -m unittest discover -s tests -v
pip install pyinstaller
python -c "import os; os.environ['QT_QPA_PLATFORM']='offscreen'; from PyQt6.QtWidgets import QApplication; app=QApplication([]); from ui_widgets import save_app_ico; os.makedirs('assets', exist_ok=True); save_app_ico('assets/audioshare.ico')"
python -m PyInstaller AudioShare.spec --clean --noconfirm
```

---

## Ліцензія

Проєкт поширюється за ліцензією [MIT](LICENSE) — By [Semiror_78](https://semiror78.ru).

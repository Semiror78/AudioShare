# Contributing to AudioShare

Thank you for your interest in improving AudioShare!

## Development Setup

1. Ensure you have **Windows 10 / 11** and **Python 3.10+**.
2. Install runtime dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the automated test suite before and after making changes:
   ```bash
   python -m unittest discover -s tests -v
   ```

## Adding a New Language

1. Open `i18n.py`.
2. Add your `(code, native_name)` tuple to `SUPPORTED_LANGUAGES`.
3. Copy the `"en"` dictionary inside `TRANSLATIONS` (including the nested `"web"` dictionary) and translate all values while preserving `{placeholder}` tokens.
4. Add the language option to `<select id="langSelect">` in `web/index.html`.
5. Run `python -m unittest discover -s tests -v` — the translation parity test automatically verifies that every language contains the exact same keys as English and no empty strings.

## Pull Request Guidelines

- Keep external dependencies minimal (core features should remain lightweight).
- Preserve compatibility with PyInstaller frozen `.exe` builds (use `get_resource_path` from `version.py` for bundled assets).
- Verify all unit tests and `python main.py --self-test` pass before submitting.

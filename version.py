"""
Application version, freeze detection, and path helpers for AudioShare.
"""
import os
import sys

APP_NAME = "AudioShare"
__version__ = "1.0.0"
APP_LICENSE = "MIT"
APP_AUTHOR = "Semiror_78"
APP_AUTHOR_URL = "https://semiror78.ru"
APP_TAGLINE = "Low-Latency Wi-Fi Audio Streamer"


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def get_resource_path(relative_path: str) -> str:
    """Resolve a bundled resource path in source or PyInstaller frozen mode."""
    if is_frozen():
        base_dir = sys._MEIPASS  # type: ignore[attr-defined]
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, relative_path)


def _is_dir_writable(directory: str) -> bool:
    """Check whether a directory exists and allows creating/deleting files."""
    if not directory or not os.path.isdir(directory):
        return False
    probe_path = os.path.join(directory, ".audioshare_write_probe")
    try:
        with open(probe_path, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe_path)
        return True
    except OSError:
        return False


def get_app_data_dir() -> str:
    """
    Return the writable directory for user configuration files.
    When frozen: prefers the executable directory (portable mode) if writable,
    otherwise falls back to %APPDATA%\\AudioShare.
    """
    if is_frozen():
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if _is_dir_writable(exe_dir):
            return exe_dir
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        target = os.path.join(appdata, APP_NAME)
        os.makedirs(target, exist_ok=True)
        return target
    return os.path.dirname(os.path.abspath(__file__))

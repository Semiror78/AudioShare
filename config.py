"""
Persistent user configuration for AudioShare.
"""
import json
import os
from typing import Any, Dict, Optional

from i18n import LANGUAGE_CODES, detect_system_language
from version import get_app_data_dir

DEFAULT_CONFIG: Dict[str, Any] = {
    "language": None,
    "device_id": None,
    "interface_ip": None,
    "port": 8080,
    "audio_mode": "pcm_stereo",
    "pin_enabled": False,
    "pin_code": "",
    "minimize_to_tray": True,
}


class AppConfig:
    """Loads and persists application settings as JSON."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or os.path.join(get_app_data_dir(), "config.json")
        self.data: Dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        if os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    for k, v in DEFAULT_CONFIG.items():
                        self.data[k] = loaded.get(k, v)
            except Exception:
                self.data = dict(DEFAULT_CONFIG)

        if self.data.get("language") not in LANGUAGE_CODES:
            self.data["language"] = detect_system_language()

        try:
            port = int(self.data.get("port", 8080))
            if not (1024 <= port <= 65535):
                port = 8080
        except Exception:
            port = 8080
        self.data["port"] = port

        if self.data.get("audio_mode") not in ("pcm_stereo", "ulaw_stereo", "pcm_mono"):
            self.data["audio_mode"] = "pcm_stereo"

        self.data["pin_enabled"] = bool(self.data.get("pin_enabled", False))
        self.data["pin_code"] = str(self.data.get("pin_code") or "")[:4]
        self.data["minimize_to_tray"] = bool(self.data.get("minimize_to_tray", True))

    def save(self) -> bool:
        try:
            parent = os.path.dirname(os.path.abspath(self.path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROFILE_DIR = ROOT / "profiles"
SOUND_DIR = ROOT / "sounds"
CONFIG_FILE = ROOT / "settings.json"


class ProfileManager:
    def __init__(self):
        PROFILE_DIR.mkdir(exist_ok=True)
        SOUND_DIR.mkdir(exist_ok=True)
        if not (PROFILE_DIR / "default.json").exists():
            self.save([], "default")

    def list_profiles(self):
        return sorted(path.stem for path in PROFILE_DIR.glob("*.json"))

    def _path(self, name):
        safe = "".join(c for c in name if c.isalnum() or c in " _-").strip()
        if not safe:
            raise ValueError("Укажите название профиля.")
        return PROFILE_DIR / f"{safe}.json"

    def load(self, name="default"):
        path = self._path(name)
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("sounds", [])

    def save(self, sounds, name="default"):
        data = {"version": 1, "sounds": sounds}
        self._path(name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_settings(self):
        if CONFIG_FILE.exists():
            try:
                return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"output_device": None, "stop_key": "F10", "master_volume": 1.0, "theme": "Dark"}

    def save_settings(self, settings):
        CONFIG_FILE.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")

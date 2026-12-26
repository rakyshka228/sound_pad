import threading
import keyboard


class KeyManager:
    def __init__(self, play_callback, stop_callback):
        self.play_callback = play_callback
        self.stop_callback = stop_callback
        self.handles = []

    def apply(self, sounds, stop_key=""):
        self.clear()
        used = {}
        try:
            for sound in sounds:
                key = str(sound.get("hotkey", "")).strip().lower()
                sound_id = sound.get("id")
                if not key:
                    continue
                if key in used:
                    raise ValueError(f"Клавиша «{key}» назначена нескольким звукам.")
                used[key] = sound_id
                handle = keyboard.add_hotkey(
                    key,
                    lambda sid=sound_id: self.play_callback(sid),
                    suppress=False,
                    trigger_on_release=False,
                )
                self.handles.append(handle)
            if stop_key:
                if stop_key.lower() in used:
                    raise ValueError("Клавиша остановки уже назначена одному из звуков.")
                self.handles.append(keyboard.add_hotkey(
                    stop_key, self.stop_callback, suppress=False, trigger_on_release=False
                ))
        except Exception:
            self.clear()
            raise

    def clear(self):
        for handle in self.handles:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self.handles.clear()

    def close(self):
        self.clear()

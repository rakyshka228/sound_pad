from __future__ import annotations

import threading
from pathlib import Path

import miniaudio
import numpy as np
import sounddevice as sd

SAMPLE_RATE = 44100
CHANNELS = 2


class AudioEngine:
    """Микшер: несколько звуков могут проигрываться одновременно."""

    def __init__(self):
        self._lock = threading.RLock()
        self._clips: list[dict] = []
        self._stream = None
        self._device = None
        self.master_volume = 1.0

    @staticmethod
    def output_devices():
        result = []
        for index, device in enumerate(sd.query_devices()):
            if int(device.get("max_output_channels", 0)) > 0:
                result.append((index, device["name"]))
        return result

    @staticmethod
    def recommended_device():
        for index, name in AudioEngine.output_devices():
            if "cable input" in name.lower() or "virtual" in name.lower():
                return index
        return None

    def start(self, device=None):
        self.stop_stream()
        self._device = device
        self._stream = sd.OutputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="float32",
            device=device,
            blocksize=1024,
            callback=self._callback,
        )
        self._stream.start()

    def stop_stream(self):
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    @staticmethod
    def load_audio(path: str) -> np.ndarray:
        decoded = miniaudio.decode_file(
            str(Path(path)),
            output_format=miniaudio.SampleFormat.FLOAT32,
            nchannels=CHANNELS,
            sample_rate=SAMPLE_RATE,
        )
        audio = np.frombuffer(decoded.samples, dtype=np.float32).copy()
        if audio.size == 0:
            raise ValueError("В аудиофайле нет данных.")
        return audio.reshape(-1, CHANNELS)

    def play(self, audio: np.ndarray, volume=1.0):
        with self._lock:
            self._clips.append({"audio": audio, "position": 0, "volume": float(volume)})

    def stop_all(self):
        with self._lock:
            self._clips.clear()

    def set_master_volume(self, value: float):
        with self._lock:
            self.master_volume = max(0.0, min(1.0, float(value)))

    def _callback(self, outdata, frames, _time, _status):
        mixed = np.zeros((frames, CHANNELS), dtype=np.float32)
        with self._lock:
            alive = []
            for clip in self._clips:
                audio = clip["audio"]
                start = clip["position"]
                end = min(start + frames, len(audio))
                count = end - start
                if count > 0:
                    mixed[:count] += audio[start:end] * clip["volume"]
                    clip["position"] = end
                if end < len(audio):
                    alive.append(clip)
            self._clips = alive
            master = self.master_volume
        np.clip(mixed * master, -1.0, 1.0, out=outdata)

    def close(self):
        self.stop_all()
        self.stop_stream()

"""Microphone capture with a live level for the pill's waveform."""
import threading

import numpy as np
import sounddevice as sd

from .stt import RATE

MAX_SECONDS = 300  # a stuck key must not record forever


def _wasapi() -> int | None:
    return next((i for i, h in enumerate(sd.query_hostapis()) if "WASAPI" in h["name"]), None)


def list_microphones() -> list[str]:
    """Input device names as Windows shows them (WASAPI gives full, correctly encoded names)."""
    api = _wasapi()
    return list(dict.fromkeys(d["name"] for d in sd.query_devices()
                              if d["max_input_channels"] > 0 and d["hostapi"] == api))


def _open_args(name: str) -> dict:
    api = _wasapi()
    for i, d in enumerate(sd.query_devices()):
        if name and d["max_input_channels"] > 0 and d["hostapi"] == api and d["name"] == name:
            # WASAPI runs at the device's own rate; let Windows resample to 16 kHz
            return {"device": i, "extra_settings": sd.WasapiSettings(auto_convert=True)}
    return {}  # "" or unplugged device -> Windows default input


class Recorder:
    def __init__(self, on_level=lambda level: None, device: str = ""):
        self.on_level = on_level
        self.device = device
        self._chunks: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()

    def _callback(self, data, frames, time_info, status):
        mono = data[:, 0].copy()
        with self._lock:
            if sum(c.size for c in self._chunks) < RATE * MAX_SECONDS:
                self._chunks.append(mono)
        # RMS scaled so normal speech lands around 0.3-0.8
        self.on_level(min(1.0, float(np.sqrt(np.mean(mono ** 2))) * 12))

    def start(self) -> None:
        with self._lock:
            self._chunks = []
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                      blocksize=800, callback=self._callback,
                                      **_open_args(self.device))
        self._stream.start()

    def snapshot(self) -> np.ndarray:
        """Everything recorded so far, while still recording."""
        with self._lock:
            chunks = list(self._chunks)
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

    def stop(self) -> np.ndarray:
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            chunks, self._chunks = self._chunks, []
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)

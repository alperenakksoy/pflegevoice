"""Speech to text with a self-hosted Whisper model.

Audio is decoded in memory and never written to disk. A voice-activity detector
runs first, for two reasons: Whisper hears at most 30 seconds at once, and it
invents sentences when it is given silence.
"""

from __future__ import annotations

import io
import re
import threading
from dataclasses import dataclass
from typing import Any, Protocol

import av
import numpy as np
import numpy.typing as npt
import sherpa_onnx

from app.config import Settings

SAMPLE_RATE = 16_000
MAX_CHUNK_SECONDS = 28
_VAD_WINDOW = 512

Samples = npt.NDArray[np.float32]


class UnusableAudio(ValueError):
    """The recording cannot be decoded or is too long."""


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    audio_seconds: float


_PRESSURE = re.compile(
    r"(?<![\d.,])(\d{2,3})[.,] ?(\d{2,3})(?:[.,](\d{2,3}))?(?![\d.,]*\d)(?!\s*(?:kg|kilo|ml|mg|€|euro))",
    re.IGNORECASE,
)


def repair_blood_pressure(text: str) -> str:
    """Undo a typical Whisper reading: "one fifty-two, eighty-eight" becomes "152,88".

    Left alone, that is a plausible-looking systolic pressure of 152.88 without a
    diastolic one. Only pairs that can be a blood pressure and can hardly be
    anything else are changed; the nurse sees the repaired text.
    """

    def repair(match: re.Match[str]) -> str:
        systolic, diastolic = int(match[1]), int(match[2])
        if not (80 <= systolic <= 260 and 40 <= diastolic <= 140 and systolic - diastolic >= 15):
            return match[0]
        rest = f", {match[3]}" if match[3] else ""
        return f"{systolic}/{diastolic}{rest}"

    return _PRESSURE.sub(repair, text)


class SpeechToText(Protocol):
    def transcribe(self, audio: bytes, language: str | None) -> Transcript: ...


def decode_audio(audio: bytes, max_seconds: int) -> Samples:
    """Decode whatever the phone recorded (WebM/Opus, MP4/AAC, WAV) to 16 kHz mono."""
    parts: list[Samples] = []
    total = 0
    try:
        with av.open(io.BytesIO(audio), mode="r") as container:
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=SAMPLE_RATE)
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    parts.append(resampled.to_ndarray()[0])
                    total += resampled.samples
                if total > max_seconds * SAMPLE_RATE:
                    raise UnusableAudio(f"recording is longer than {max_seconds} seconds")
            for resampled in resampler.resample(None):
                parts.append(resampled.to_ndarray()[0])
    except (av.FFmpegError, IndexError) as error:
        raise UnusableAudio("recording could not be decoded") from error
    if not parts:
        raise UnusableAudio("recording is empty")
    return np.concatenate(parts).astype(np.float32)


def join_speech(segments: list[tuple[int, int]], total: int) -> list[tuple[int, int]]:
    """Merge neighbouring speech segments into chunks that Whisper can hear at once.

    Longer chunks give the model more context. A little padding keeps the
    beginnings and ends of words that the detector cut off.
    """
    limit = MAX_CHUNK_SECONDS * SAMPLE_RATE
    padding = SAMPLE_RATE // 5
    chunks: list[tuple[int, int]] = []
    for start, end in segments:
        start, end = max(0, start - padding), min(total, end + padding)
        if chunks and end - chunks[-1][0] <= limit:
            chunks[-1] = (chunks[-1][0], end)
        else:
            chunks.append((start, end))
    return chunks


class WhisperSpeechToText:
    def __init__(self, settings: Settings) -> None:
        folder = settings.models_dir / "sherpa-onnx-whisper-turbo"
        vad_model = settings.models_dir / "silero_vad.onnx"
        if not folder.is_dir() or not vad_model.is_file():
            raise FileNotFoundError(
                f"speech model missing in {settings.models_dir}: run scripts/fetch_models.py"
            )
        self._vad_model = str(vad_model)
        self._max_seconds = settings.max_audio_seconds
        self._recognizer: Any = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(folder / "turbo-encoder.int8.onnx"),
            decoder=str(folder / "turbo-decoder.int8.onnx"),
            tokens=str(folder / "turbo-tokens.txt"),
            language="",
            num_threads=settings.asr_threads,
        )
        # Each decode already uses all configured threads; run one at a time.
        self._lock = threading.Lock()

    def transcribe(self, audio: bytes, language: str | None) -> Transcript:
        samples = decode_audio(audio, self._max_seconds)
        seconds = len(samples) / SAMPLE_RATE
        texts: list[str] = []
        heard: str | None = None
        for start, end in join_speech(self._find_speech(samples), len(samples)):
            stream = self._recognizer.create_stream()
            # The default of 6 tokens per second silently cuts off the end of notes with long
            # medical words. This leaves room; Whisper normally stops by itself.
            stream.set_option("max_tokens_per_second", "20")
            # After the first chunk, stay with the language that was heard there.
            chosen = language or heard
            if chosen:
                stream.set_option("language", chosen)
            stream.accept_waveform(SAMPLE_RATE, samples[start:end])
            with self._lock:
                self._recognizer.decode_stream(stream)
            heard = heard or stream.result.lang
            if text := stream.result.text.strip():
                texts.append(text)
        return Transcript(repair_blood_pressure(" ".join(texts)), language or heard or "", seconds)

    def _find_speech(self, samples: Samples) -> list[tuple[int, int]]:
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = self._vad_model
        config.silero_vad.threshold = 0.4  # wards are noisy: prefer hearing too much to missing a word
        config.silero_vad.min_silence_duration = 0.5
        config.silero_vad.min_speech_duration = 0.2
        config.silero_vad.max_speech_duration = MAX_CHUNK_SECONDS - 1
        config.sample_rate = SAMPLE_RATE
        detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=self._max_seconds + 10)
        segments: list[tuple[int, int]] = []

        def collect() -> None:
            while not detector.empty():
                segments.append((detector.front.start, detector.front.start + len(detector.front.samples)))
                detector.pop()

        for offset in range(0, len(samples), _VAD_WINDOW):
            window = samples[offset : offset + _VAD_WINDOW]
            if len(window) < _VAD_WINDOW:
                window = np.pad(window, (0, _VAD_WINDOW - len(window)))
            detector.accept_waveform(window)
            collect()
        detector.flush()
        collect()
        return segments

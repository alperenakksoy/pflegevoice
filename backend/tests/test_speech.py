import io
import threading
from types import SimpleNamespace

import av
import numpy as np
import pytest

from app.pipeline import speech
from app.pipeline.speech import SAMPLE_RATE, UnusableAudio, decode_audio, join_speech, repair_blood_pressure


@pytest.mark.parametrize(
    ("heard", "repaired"),
    [
        ("tansiyonu 152,88, nabız 96.", "tansiyonu 152/88, nabız 96."),
        ("tansiyonu 152.88.96. Öğle", "tansiyonu 152/88, 96. Öğle"),
        ("Blutdruck 120, 80", "Blutdruck 120/80"),
        ("RR 95.60", "RR 95/60"),
    ],
)
def test_blood_pressure_is_repaired(heard, repaired):
    assert repair_blood_pressure(heard) == repaired


@pytest.mark.parametrize(
    "text",
    [
        "Temperatur 38,2",
        "Gewicht 102,50 kg",
        "150.000 Einheiten",
        "1.200 ml",
        "Blutdruck 152/88",
        "Gewicht 82,45 Kilo",
        "am 24.12.2026",
    ],
)
def test_other_numbers_stay_as_they_are(text):
    assert repair_blood_pressure(text) == text


def recording(seconds: float, container: str, codec: str) -> bytes:
    """What a phone's browser would upload."""
    buffer = io.BytesIO()
    with av.open(buffer, "w", format=container) as out:
        stream = out.add_stream(codec, rate=48_000, layout="mono")
        t = np.arange(int(48_000 * seconds)) / 48_000
        samples = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)[None, :]
        frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout="mono")
        frame.sample_rate = 48_000
        resampler = av.AudioResampler(
            format=stream.format, layout="mono", rate=48_000, frame_size=stream.frame_size or 960
        )
        for part in [*resampler.resample(frame), *resampler.resample(None), None]:
            for packet in stream.encode(part):
                out.mux(packet)
    return buffer.getvalue()


@pytest.mark.parametrize(("container", "codec"), [("webm", "libopus"), ("mp4", "aac"), ("wav", "pcm_s16le")])
def test_decodes_what_android_and_iphone_record(container, codec):
    samples = decode_audio(recording(2, container, codec), 10)
    assert len(samples) / SAMPLE_RATE == pytest.approx(2, abs=0.1)
    assert 0.2 < np.abs(samples).max() < 0.4


def test_unusable_audio_is_refused():
    with pytest.raises(UnusableAudio):
        decode_audio(b"not audio", 10)
    with pytest.raises(UnusableAudio):
        decode_audio(b"", 10)
    with pytest.raises(UnusableAudio):
        decode_audio(recording(3, "webm", "libopus"), 2)


def test_chunks_never_exceed_what_whisper_hears():
    second = SAMPLE_RATE
    segments = [(i * 10 * second, i * 10 * second + 8 * second) for i in range(9)]
    chunks = join_speech(segments, 90 * second)
    assert all(end - start <= 28 * second for start, end in chunks)
    assert len(chunks) == 5
    assert chunks[0][0] <= segments[0][0] and chunks[-1][1] >= segments[-1][1]
    assert join_speech([], 10) == []


def test_the_end_of_a_note_with_long_words_is_not_cut_off(monkeypatch):
    """The engine's default limit dropped "...wegsinfekt" from "Verdacht auf Harnwegsinfekt"."""
    options = {}

    class Stream:
        result = SimpleNamespace(text="Verdacht auf Harnwegsinfekt.", lang="de")

        def set_option(self, key, value):
            options[key] = value

        def accept_waveform(self, rate, samples):
            pass

    whisper = object.__new__(speech.WhisperSpeechToText)
    whisper._max_seconds, whisper._lock = 60, threading.Lock()
    whisper._recognizer = SimpleNamespace(create_stream=Stream, decode_stream=lambda stream: None)
    monkeypatch.setattr(whisper, "_find_speech", lambda samples: [(0, len(samples))])
    monkeypatch.setattr(speech, "decode_audio", lambda audio, limit: np.zeros(16_000, dtype=np.float32))
    assert whisper.transcribe(b"", "de").text == "Verdacht auf Harnwegsinfekt."
    assert int(options["max_tokens_per_second"]) >= 15

"""Explicit, local-only English speech for the Kestrel terminal."""
from __future__ import annotations

import argparse
from array import array
from dataclasses import dataclass
import hashlib
import io
import math
from pathlib import Path
import sys
from typing import Iterable, Protocol
import unicodedata
import wave

MAX_TEXT = 400
MAX_SECONDS = 45
SAMPLE_RATE = 24_000
MODEL_FILE = "kokoro-v1.0.int8.onnx"
VOICES_FILE = "voices-v1.0.bin"
# Pin the two public model files rather than loading arbitrary ONNX/preset data.
ASSET_DIGESTS = {
    MODEL_FILE: "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c",
    VOICES_FILE: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


class VoiceError(Exception):
    """Expected setup, input, or playback failure."""


@dataclass(frozen=True)
class VoicePreset:
    voice: str
    speed: float


# These are voicing and pacing controls, not emotion labels understood by the model.
PRESETS = {
    "warm": VoicePreset("af_heart", 0.95),
    "composed": VoicePreset("af_bella", 0.90),
    "bright": VoicePreset("af_heart", 1.06),
}


class Synthesizer(Protocol):
    def synthesize(self, text: str, preset: VoicePreset) -> tuple[Iterable[float], int]:
        ...


class KokoroVoice:
    """Lazily load local assets through a small, explicit CPU session."""

    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        self._engine = None

    def synthesize(self, text: str, preset: VoicePreset) -> tuple[Iterable[float], int]:
        if self._engine is None:
            model, voices = self.model_dir / MODEL_FILE, self.model_dir / VOICES_FILE
            if not model.is_file() or not voices.is_file():
                raise VoiceError(f"Voice assets missing. Install {MODEL_FILE} and {VOICES_FILE} first.")
            for path in (model, voices):
                with path.open("rb") as source:
                    digest = hashlib.file_digest(source, "sha256").hexdigest()
                if digest != ASSET_DIGESTS[path.name]:
                    raise VoiceError(f"Voice asset checksum mismatch: {path.name}.")
            try:
                from kokoro_onnx import Kokoro
                import onnxruntime as ort
            except ImportError as exc:
                raise VoiceError("Voice backend unavailable. Install the optional voice dependencies.") from exc
            try:
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                options.inter_op_num_threads = 1
                options.log_severity_level = 3
                session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
                self._engine = Kokoro.from_session(session, str(voices))
            except Exception as exc:
                raise VoiceError("Voice initialization failed. Check the local asset versions and dependencies.") from exc
        try:
            return self._engine.create(text, voice=preset.voice, speed=preset.speed, lang="en-us")
        except Exception as exc:
            raise VoiceError("Local synthesis failed. Try shorter English text.") from exc


def render_wav(text: str, backend: Synthesizer, preset: str = "warm") -> bytes:
    """Render a single explicit message. No transcript, command, or journal is fetched."""
    if preset not in PRESETS:
        raise VoiceError("Unknown voice preset.")
    if len(text) > MAX_TEXT:
        raise VoiceError(f"Use at most {MAX_TEXT} characters for one spoken update.")
    if any(unicodedata.category(c).startswith("C") and c not in "\t\r\n" for c in text):
        raise VoiceError("Speech input must be plain text without control characters.")
    plain = " ".join(text.split())
    if not plain or not any(c.isalnum() for c in plain):
        raise VoiceError("Supply text with at least one word or number.")
    samples, rate = backend.synthesize(plain, PRESETS[preset])
    if rate != SAMPLE_RATE:
        raise VoiceError("Unexpected sample rate from the voice backend.")
    pcm = array("h")
    for sample in samples:
        if len(pcm) >= SAMPLE_RATE * MAX_SECONDS:
            raise VoiceError("The spoken update is too long.")
        value = float(sample)
        if not math.isfinite(value):
            raise VoiceError("The voice backend returned invalid audio.")
        pcm.append(round(max(-1.0, min(1.0, value)) * 32767))
    if not pcm or not any(pcm):
        raise VoiceError("The voice backend returned no audible audio.")
    if sys.byteorder != "little":
        pcm.byteswap()
    sink = io.BytesIO()
    with wave.open(sink, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())
    return sink.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("render", "speak"))
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="An explicit short message. Use --stdin to avoid shell history.")
    source.add_argument("--stdin", action="store_true", help="Read a short message from standard input.")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--preset", choices=PRESETS, default="warm")
    parser.add_argument("--out", type=Path, help="New WAV path, required only for render.")
    args = parser.parse_args()
    if (args.mode == "render") != (args.out is not None):
        parser.error("Provide --out only for render.")
    if args.out is not None and args.out.suffix.lower() != ".wav":
        parser.error("--out must use a .wav extension.")
    if args.mode == "speak" and sys.platform != "win32":
        parser.error("Playback is Windows-only. Use render to create a WAV on this computer.")
    try:
        if args.out is not None and args.out.exists():
            raise VoiceError("The WAV already exists. Choose a new output path.")
        speech = args.text if args.text is not None else sys.stdin.read(MAX_TEXT + 1)
        result = render_wav(speech, KokoroVoice(args.model_dir), args.preset)
        if args.out is not None:
            with args.out.open("xb") as output:
                output.write(result)
        else:
            import winsound
            winsound.PlaySound(result, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    except (VoiceError, OSError, RuntimeError) as exc:
        print(f"Kestrel voice: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from kestrel.voice import KokoroVoice, MAX_TEXT, MODEL_FILE, PRESETS, VOICES_FILE, VoiceError, main, render_wav


class FakeBackend:
    def __init__(self, samples=(-2.0, 0.0, 2.0), rate=24_000):
        self.samples = samples
        self.rate = rate
        self.calls = []

    def synthesize(self, text, preset):
        self.calls.append((text, preset))
        return self.samples, self.rate


class VoiceTests(unittest.TestCase):
    def test_wav_is_pcm_and_uses_selected_voice(self):
        backend = FakeBackend()
        with wave.open(io.BytesIO(render_wav(" System\n checked. ", backend, "bright"))) as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 24000))
            self.assertEqual(wav.getnframes(), 3)
            self.assertEqual(wav.readframes(3), b"\x01\x80\x00\x00\xff\x7f")
        self.assertEqual(backend.calls, [("System checked.", PRESETS["bright"])])

    def test_bad_input_is_rejected_before_loading_model(self):
        backend = FakeBackend()
        for text in ("  ", "!!!", "x" * (MAX_TEXT + 1), "hello\x1bworld", "hello\u202eworld"):
            with self.subTest(text=text[:12]), self.assertRaises(VoiceError):
                render_wav(text, backend)
        with self.assertRaises(VoiceError):
            render_wav("valid", backend, "unknown")
        self.assertEqual(backend.calls, [])

    def test_invalid_output_is_not_returned(self):
        for backend in (FakeBackend(samples=()), FakeBackend((0.0,)), FakeBackend((float("nan"),)), FakeBackend(rate=16_000)):
            with self.subTest(backend=backend), self.assertRaises(VoiceError):
                render_wav("test voice", backend)

    def test_missing_assets_are_reported_without_loading_backend(self):
        with patch.object(Path, "is_file", return_value=False), self.assertRaisesRegex(VoiceError, "assets missing"):
            render_wav("test voice", KokoroVoice(Path("no assets")))

    def test_modified_model_is_rejected_without_loading_backend(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for filename in (MODEL_FILE, VOICES_FILE):
                (root / filename).write_bytes(b"not a trusted model")
            with self.assertRaisesRegex(VoiceError, "checksum mismatch"):
                render_wav("test voice", KokoroVoice(root))

    def test_cli_never_replaces_existing_output(self):
        cmd = ["voice", "render", "--text", "my update", "--model-dir", ".", "--out", "exists.wav"]
        with patch("sys.argv", cmd), patch.object(Path, "exists", return_value=True), patch("kestrel.voice.render_wav") as render:
            with patch("sys.stderr", new=io.StringIO()):
                self.assertEqual(main(), 1)
        render.assert_not_called()


if __name__ == "__main__":
    unittest.main()

# Kestrel voice prototype

Kestrel can speak an **explicit short English update** using a local CPU
Kokoro model. It does not automatically voice chats, terminal output, journals,
files or model responses. There is no microphone listener, cloud inference,
voice cloning or autonomous action path. The standard Kestrel CLI remains
unchanged and does not load the speech model.

## Optional Windows setup

Use a separate Python 3.11 environment outside the repo. Run these from the repo root. In Windows
PowerShell 5.1:

~~~powershell
$voiceVenv = Join-Path $env:LOCALAPPDATA 'Kestrel\voice-venv'
py -3.11 -m venv $voiceVenv
& "$voiceVenv\Scripts\python.exe" -m pip install 'kokoro-onnx==0.6.1'
$voiceDir = Join-Path $env:LOCALAPPDATA 'Kestrel\voice'
New-Item -ItemType Directory -Path $voiceDir -Force | Out-Null
~~~

Obtain the two files from the upstream
[Kokoro ONNX model-files-v1.1 release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1)
and place them in the voice directory:

- **kokoro-v1.0.int8.onnx** (SHA-256: ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c)
- **voices-v1.0.bin** (SHA-256: bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d)

Kestrel verifies these checksums and never downloads models at runtime. Keep
the virtual environment and model files out of Git. See the upstream
[kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) and
[Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) projects for licenses and
model details.

## Use

~~~powershell
& "$voiceVenv\Scripts\python.exe" -m kestrel.voice speak --model-dir $voiceDir --preset warm --text 'Ready when you are.'
& "$voiceVenv\Scripts\python.exe" -m kestrel.voice render --model-dir $voiceDir --preset composed --text 'The check has finished.' --out .\trial.wav
~~~

Presets: **warm**, **composed**, and **bright**. They select a synthetic female
voice and speaking pace; these aren't guarantees of human emotion. The model
uses English pronunciation. `speak` uses native Windows in-memory audio;
`render` writes a new WAV, refuses to overwrite existing files, and also works
in the Linux test environment. For text you do not want in the command-line
history, use `--stdin` instead of `--text` and supply the message through
standard input. Output text isn't logged by this module, but what you play is
audible nearby and exported WAVs contain the spoken content.

The regular test suite can run without model files or optional libraries:

~~~powershell
python -m unittest discover -s tests -p test_voice.py -v
~~~

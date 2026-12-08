S=/e/dev/kestrel/spike
python -m venv $S/trainvenv && P=$S/trainvenv/Scripts/python.exe
$P -m pip install -q --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && echo torch-ok
$P -m pip install -q --no-cache-dir transformers peft safetensors accelerate && echo hf-ok
$P -c "import torch,transformers,peft;print(torch.__version__,transformers.__version__,peft.__version__)"
mkdir -p $S/dl/hf-qwen35-08b; H=https://huggingface.co/Qwen/Qwen3.5-0.8B/resolve/main
for f in config.json chat_template.jinja merges.txt model.safetensors-00001-of-00001.safetensors model.safetensors.index.json preprocessor_config.json tokenizer.json tokenizer_config.json video_preprocessor_config.json vocab.json; do curl -sfL -o $S/dl/hf-qwen35-08b/$f $H/$f || echo "fail $f"; done; echo MODELDONE

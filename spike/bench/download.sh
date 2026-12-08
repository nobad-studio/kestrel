set -e
S=/e/dev/kestrel/spike; D=$S/dl
R=https://github.com/ggml-org/llama.cpp/releases/download/b12669
curl -sL -o $D/llama-cpu.zip $R/llama-b12669-bin-win-cpu-x64.zip && (cd $D/llama-cpu && unzip -oq ../llama-cpu.zip) && echo "llama-cpu ok"
curl -sL -o $D/llama-vulkan.zip $R/llama-b12669-bin-win-vulkan-x64.zip && (cd $D/llama-vulkan && unzip -oq ../llama-vulkan.zip) && echo "llama-vulkan ok"
H=https://huggingface.co
curl -sL -o $D/models/Qwen3.5-2B-Q4_K_M.gguf $H/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf && echo "qwen3.5-2b ok"
curl -sL -o $D/models/Qwen3.5-4B-Q4_K_M.gguf $H/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf && echo "qwen3.5-4b ok"
curl -sL -o $D/models/MiniCPM5-2B-Q4_K_M.gguf $H/openbmb/MiniCPM5-2B-GGUF/resolve/main/MiniCPM5-2B-Q4_K_M.gguf && echo "minicpm5 ok"
for f in openvino_model.bin openvino_model.xml openvino_tokenizer.bin openvino_tokenizer.xml openvino_detokenizer.bin openvino_detokenizer.xml config.json generation_config.json tokenizer.json tokenizer_config.json; do curl -sfL -o $D/ov-qwen3-4b/$f $H/OpenVINO/Qwen3-4B-int4-ov/resolve/main/$f || echo "skip $f"; done; echo "ov ok"
ls -la $D/models $D/ov-qwen3-4b; echo ALLDONE

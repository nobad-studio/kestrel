import sys, time, json, os, torch, psutil
sys.path.insert(0, os.path.dirname(__file__))
import train_lora as T
from transformers import AutoModelForCausalLM
from peft import LoraConfig, get_peft_model
dt = {"fp32": torch.float32, "bf16": torch.bfloat16}[sys.argv[1]]
tok = T.AutoTokenizer.from_pretrained(T.BASE)
m = AutoModelForCausalLM.from_pretrained(T.BASE, dtype=dt)
m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False}); m.enable_input_require_grads()
m = get_peft_model(m, LoraConfig(r=16, lora_alpha=32, target_modules="all-linear", task_type="CAUSAL_LM"))
r = json.loads(open(r"E:\dev\kestrel\spike\train\batch1.jsonl", encoding="utf-8").readline())
p = T.as_ids(T.prompt_ids(tok, r["request"])); a = tok(json.dumps(r["intent"]) + tok.eos_token, add_special_tokens=False)["input_ids"]
ids = torch.tensor([p + a]); lab = torch.tensor([[-100] * len(p) + a])
print("tokens", ids.shape[1], flush=True)
for i in range(2):
    t = time.time(); m(input_ids=ids, labels=lab).loss.backward()
    print(sys.argv[1], "fwd+bwd", round(time.time() - t, 1), "s  RSS", round(psutil.Process().memory_info().rss / 2**30, 2), "GB", flush=True)

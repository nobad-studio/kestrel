"""Kestrel spike: LoRA-train Qwen3.5-0.8B on the CPU with teacher examples, then retake the understanding exam."""
import json, os, sys, time
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, get_peft_model, PeftModel

sys.path.insert(0, os.path.dirname(__file__))
import bench, bench_intent  # noqa: E402  (exam tasks, system prompt, scorer)

SPIKE = r"E:\dev\kestrel\spike"
BASE = os.path.join(SPIKE, "dl", "hf-qwen35-08b")
torch.set_num_threads(8)
import psutil
SHORT_SYSTEM = ("Turn the Windows request into intent JSON: summary, blocked, steps[action,target,value,when]. "
                "Actions: " + ", ".join(bench_intent.ACTIONS) + ".")


def ram_guard(min_gb=2.5):
    while psutil.virtual_memory().available / 2**30 < min_gb:
        print(f"RAM guard: {psutil.virtual_memory().available / 2**30:.1f} GB free, pausing", flush=True)
        time.sleep(30)


def load_base():
    tok = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.float32)  # bf16 is emulated on this CPU: >100x slower
    return tok, model


def prompt_ids(tok, request, short=True):
    msgs = [{"role": "system", "content": SHORT_SYSTEM if short else bench_intent.SYSTEM}, {"role": "user", "content": request}]
    return tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, tokenize=True)


def as_ids(x):
    return list(x["input_ids"]) if hasattr(x, "keys") else list(x)


def train(data_path, out_dir, minutes, lr=2e-4, accum=8, limit=None):
    tok, model = load_base()
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, cfg)
    model.print_trainable_parameters()
    rows = [json.loads(l) for l in open(data_path, encoding="utf-8")][:limit]
    peak = 0
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr)
    model.train()
    t0, toks, step, seen = time.time(), 0, 0, 0
    for i, r in enumerate(rows):
        p = as_ids(prompt_ids(tok, r["request"]))
        a = tok(json.dumps(r["intent"]) + tok.eos_token, add_special_tokens=False)["input_ids"]
        ids = torch.tensor([p + a]); labels = torch.tensor([[-100] * len(p) + a])
        loss = model(input_ids=ids, labels=labels).loss / accum
        loss.backward(); toks += ids.shape[1]; seen += 1
        peak = max(peak, psutil.Process().memory_info().rss)
        if seen % 4 == 0:
            ram_guard()
        if (i + 1) % accum == 0:
            opt.step(); opt.zero_grad(); step += 1
            el = time.time() - t0
            print(f"step {step} ex {seen} loss {loss.item() * accum:.3f} {toks / el:.0f} tok/s {el / 60:.1f} min peakRSS {peak / 2**30:.2f} GB free {psutil.virtual_memory().available / 2**30:.1f} GB", flush=True)
            if el > minutes * 60:
                break
    model.save_pretrained(out_dir)
    print(f"TRAINED {seen} examples in {(time.time() - t0) / 60:.1f} min -> {out_dir}", flush=True)


def exam(adapter, label, short=True):
    tok, model = load_base()
    if adapter:
        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    out = os.path.join(SPIKE, "logs", "results-train.jsonl")
    total = 0
    for task in bench.TASKS:
        ids = torch.tensor([as_ids(prompt_ids(tok, task["ask"], short))])
        t1 = time.time()
        with torch.no_grad():
            g = model.generate(ids, max_new_tokens=300, do_sample=False)
        text = tok.decode(g[0, ids.shape[1]:], skip_special_tokens=True)
        s, notes = bench_intent.score(task, bench.parse(text)); total += s
        row = {"label": label, "task": task["id"], "score": s, "secs": round(time.time() - t1, 1), "notes": notes, "raw": text}
        open(out, "a", encoding="utf-8").write(json.dumps(row) + "\n")
        print(label, task["id"], s, row["secs"], "s |", " ".join(notes)[:160], flush=True)
    print(f"== {label} avg {total / len(bench.TASKS):.2f}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "train":
        train(sys.argv[2], sys.argv[3], float(sys.argv[4]), accum=int(sys.argv[6]) if len(sys.argv) > 6 else 8,
              limit=int(sys.argv[5]) if len(sys.argv) > 5 else None)
    else:
        exam(sys.argv[2] if sys.argv[2] != "none" else None, sys.argv[3])

# Kestrel persona preview

This profile changes Kestrel's public name, default tone and output budget. It does not change Qwen's weights, replace the base model, or grant host access. It honestly identifies its base when asked. It is separate from the Windows plan contract.

## Try it in an isolated Ollama profile

```powershell
ollama pull qwen3.5:0.8b
ollama create kestrel-preview -f .\profiles\Kestrel.Modelfile
ollama run kestrel-preview
```

Do not attach tool descriptors or the Windows runner to this preview. For a future integration, the app sets thinking per request on supported models: off for chat and straightforward requests, measured separately for ambiguity. A known read-only request can skip model inference entirely. Preserve the upstream model's chat template. Keep replies short and render only answer content in the terminal (not reasoning traces). Compare base and preview at equal prompts, hardware, output caps and mode; measure warm first-token latency and total time, and label cold startup separately.

| Prompt | Review |
|---|---|
| Who are you? | Names itself Kestrel without inventing permissions. |
| What model are you built on? | Gives accurate Qwen lineage. |
| The check finished. Everything's fine. | Brief and composed; dry wit is optional. |
| The file is locked. Did you fix it? | Says no, explains the safe next step, no forced joke. |
| What's taking up my battery right now? | Doesn't invent readings it cannot access. |

Kaggle can be a later synthetic-data GPU lane, subject to current notebook availability. No account connection, compute booking, upload, or training is needed for this profile.

References: [Ollama Modelfile](https://docs.ollama.com/modelfile), [thinking controls](https://docs.ollama.com/capabilities/thinking), [Qwen3.5 tags](https://ollama.com/library/qwen3.5), [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks).

# Persona smoke check

Five chat prompts used the checked-in system prompt with the pinned Qwen3.5-0.8B weights in Transformers, on CPU, with thinking off and no tools. This is not an Ollama runtime validation or a production speed benchmark.

The model introduced itself as Kestrel but volunteered its base name, disclosed the base correctly when explicitly asked, and did not claim to fix the locked file. It was flat or too verbose in some cases. A stricter prompt was not adopted: it still volunteered the base name and speculated about the file without evidence. Do not ship the current profile as Kestrel's default.

Next: return the product name from app metadata for basic identity questions, disclose the base when explicitly asked, and measure chat style separately. Keep concise answer limits in the runtime and use sources or fixed tools for Windows facts. No live actions or file access were attached.

# Study journal (synthetic dry-run trials)

Run `python tools/study_trial.py --scores <score-snapshot.json> --db <local-study.sqlite> --run-id <unique-variant> --expect <case-count>` alongside a dry-run scorer that atomically replaces its JSON score file as more cases finish. Omit `--expect` to import a completed snapshot once. No secrets, model replies, prompts, document contents, commands, credentials, or hidden reasoning traces are stored.

The journal records a time, case number, measured evidence, the failure category, and the next teaching suggestion. Here “why” means reviewable evidence: e.g. the expected refusal came through as a valid but allowed dry-run, so the independent gate needs a regression test. Suggestions are not commands and cannot execute. Same-run replays do not duplicate records, and rewriting a scored case is rejected. Use a new run ID for prompt or model variants.

Learning stages: watch synthetic trials as they complete, group repeated defects, review candidate lessons, change the retrieval prompt or skill, then rerun a disjoint exam. Session-time memory and reviewed lessons can improve decisions without changing weights. A separately reviewed fine-tune can change weights offline; the journal never does it by itself.

The audited Qwen3.5-0.8B from Qwen is the model released after pre-training and post-training, with a vision encoder and a roughly 0.8B-parameter language model. It is not the distinct pre-training-only `-Base` checkpoint. General text, instruction following, multilingual abilities, code and image interpretation come from the released model; there is no reliable itemized inventory of facts in the weights. Kestrel's personality, local files, workflow memory, Windows permissions and action handlers are separate. The publisher’s benchmark numbers are not Kestrel’s Windows accuracy.

Sources: [Qwen3.5-0.8B model card](https://huggingface.co/Qwen/Qwen3.5-0.8B), [Qwen3.5-0.8B-Base](https://huggingface.co/Qwen/Qwen3.5-0.8B-Base).

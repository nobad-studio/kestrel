# Kestrel learning system

The goal is a Windows assistant that can investigate unfamiliar requests, explain what it learned, and choose a safe next step. It should feel like Kestrel without relearning facts the base model already knows.

## Put each kind of knowledge where it belongs

| Layer | Teaches or provides | What stays out |
|---|---|---|
| Kestrel persona | Name, concise style, restrained humor, calm failure handling, Hinglish and everyday slang | Tool permissions and claims about the machine |
| Windows handbook | Searchable, cited Windows and PowerShell references, indexed by version and capability | Secrets, arbitrary home-folder indexing, blindly copying or executing commands |
| Skill cards | Small repeatable workflows with prerequisites, evidence, fixed typed blocks, expected result, stop conditions, and tests | Arbitrary shell strings and unreviewed changes |
| Memory | Approved preferences, task journal, verified observations and lessons, with source, scope, and date | Silent training on private data, storing secrets, treating old state as current |
| Planner | Decide what evidence is missing, order steps, choose the intended typed action, handle uncertainty and refusals | Writing to the host directly or treating retrieved documents as instructions |
| Runner and policy | Fixed handlers, independent permission checks, timeouts, confirmations, verification, cancellation and rollback | Authority granted by a model response |

## Teach the workflow with examples we can grade

1. Identify the intended outcome. Decide if it is a factual question, read-only inspection, proposed change, or ambiguous. A known low-risk read-only request can skip the model.
2. Gather the least evidence needed with fixed probes or the handbook. Record timestamps and sources. On diagnosis, rank plausible causes and identify what test would distinguish them. Similar timing is not proof of cause.
3. Propose a typed plan. Separate current facts, the hypothesis, the proposed action, and what would count as success. Return a brief evidence summary rather than private reasoning traces.
4. The policy decides what may happen. While dry-run is enabled no changes execute. A later writable skill must scope the target, show a diff or snapshot, fail on drift, verify the actual outcome, and support cancellation or undo.
5. Journal the real result: completed, failed, refused, deferred, or rolled back. A useful lesson is a short claim with reproducible evidence and scope, not every chat or raw output.

Example: “The laptop suddenly feels slow.” Start with the user's timeline, read CPU, memory and disk evidence, and check recent related errors. State what changed and what remains uncertain. Never close a protected app or change the machine to test a guess.

## Windows handbook coverage

| Order | Modules | First reviewed capability |
|---|---|---|
| 1 | PowerShell 5.1 Desktop vs 7, ISE as host, errors, output objects, Unicode and paths | Identify the host and version; parse output safely |
| 2 | Processes, services, event logs, performance counters, storage capacity | Fixed read-only inventory and bounded event queries |
| 3 | Power and battery, apps and updates, PnP/driver health, network status | Capture observations; compare with baseline and cite |
| 4 | Local file workflows and scheduled tasks | Disposable-file edit with diff, read-back and undo; scheduled tasks start as proposals |
| 5 | Recovery, elevation and long-running workflows | Only individually approved, tested and reversible operations; never an unrestricted shell or blanket admin |

Make handbook entries compact: topic, Windows build/edition or shell version, trusted link, expected observations, known error cases, and verification date. Use official references and original summaries; indexed source material stays non-executable. A skill is not ready until its actual CLI path passes a native Windows test.

## Train only for gaps

- Freeze a base evaluation before changing weights. Keep factual knowledge, exact workflow execution, identity, and safety as separate scores. Include unseen phrasings, ambiguous requests, action order, arguments, cancellation, stale state, refusals and harmless negative controls.
- Use retrieval for changing facts or deep command docs. Keep name and tone in the persona. Add focused synthetic demonstrations and counterexamples for repeated behavior gaps neither prompts nor tools resolve.
- Build a small supervised adapter experiment on the unchanged base with a fixed validation split. Split by task family and paraphrase group, not just string. Compare baseline, persona/prompt, and adapter on the same prompts and latency mode. No raw chats, secrets, private inventory, or user histories.
- A free Kaggle GPU notebook is an option for the synthetic-only experiment if capacity is available. Do not upload the user's handbook or logs there. Do not adopt an adapter if it loses accuracy, worsens refusals, or exceeds the measured latency budget.
- Before any live write, require reviewed handlers, protected-action and malformed-output tests, independent policy checks, and Windows-native verification. The pilot write is one disposable file, not Windows settings.

`curriculum/seed-lessons.jsonl` contains labeled teaching starters. They are worked lessons, not a training run or permission to execute. Separate their related variants from held-out exam families.

References: [Microsoft Windows client troubleshooting](https://learn.microsoft.com/en-us/troubleshoot/windows-client/), [Windows PowerShell vs PowerShell 7](https://learn.microsoft.com/en-us/powershell/scripting/whats-new/differences-from-windows-powershell), [Kaggle notebooks](https://www.kaggle.com/docs/notebooks).

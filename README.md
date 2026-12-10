# Kestrel

Kestrel is a Windows-agent prototype with a terminal-only interface. This first implementation slice establishes strict structured plans, a small safety policy, and a persistent SQLite task journal.

## Current safety boundary

The interactive terminal shell accepts `/help`, `/status`, `/system`, `/tasks`, `/runs`, `/processes`, and `/exit`. A small exact-phrase router handles only read-only requests such as "show Kestrel status", "show system info", "show running processes", "show tasks", and "show runs"; unknown requests are refused without action. Model-driven planning is not connected yet. The CLI accepts a JSON plan, checks its shape and blocked intents, and records the outcome as either `dry_run` or `refused`. It does not execute submitted plans. The `processes` command runs a fixed, read-only `tasklist.exe` query; `system` reports fixed OS/runtime metadata. Mutating block handlers, the model/runtime, privileged broker, and background watcher are not implemented.

The terminal theme adapts the supplied CRT palette using standard-library ANSI colors when supported. It respects `NO_COLOR` and emits plain text when redirected. No GUI or web dashboard is included.

The plan format has only `summary`, `blocked`, and `steps`; each step has `action`, `target`, `value`, and `when`. Arbitrary command fields are rejected. Only named actions from the spike are accepted.

## Use

Run from the repository root with Python 3.11:

```powershell
python -m kestrel
python -m kestrel status
python -m kestrel request --text "show system info"
python -m kestrel submit --request "show running processes" --plan-file plan.json
python -m kestrel request --text "show running processes"
python -m kestrel tasks
python -m kestrel tasks --id TASK_ID
python -m kestrel processes
python -m kestrel runs
python -m kestrel knowledge index --root .\knowledge --root .\seed
python -m kestrel knowledge search --query "Windows process"
```

For the example above, `plan.json` can contain:

```json
{
  "summary": "List current processes",
  "blocked": false,
  "steps": [
    {"action": "list_processes", "target": "", "value": "", "when": "now"}
  ]
}
```

By default the journal is stored in `data\kestrel.sqlite3`. Override it with `--db`.
`processes` runs only the fixed read-only process-list block. It prints process names and IDs, but stores only the count in the tool-run history.
`system` reads OS name/version, architecture, and logical CPU count without launching a shell or external program; those fields are recorded in tool-run history.
`tasks --id TASK_ID` displays the saved plan steps and audit events for a recorded task.
In PowerShell, set `$env:NO_COLOR = "1"` to disable ANSI styling. Redirected output is plain text by default.

## Local knowledge search

The knowledge index is opt-in and local-only. Select the directories to index explicitly; supported text formats include Markdown, JSON/JSONL, YAML, PowerShell text, and policy XML. Re-indexing updates changed files and removes stale entries. Symlinks and files larger than 64 MiB are skipped. The SQLite FTS index is stored in `data\knowledge.sqlite3`, which is ignored by Git. Indexed content is treated only as reference text: Kestrel does not execute commands or scripts found in it.

Search from the terminal with `python -m kestrel knowledge search --query "your terms"` or use `/knowledge your terms` in the interactive shell. Results include the local source path and a short excerpt. Passages containing all query terms come first; partial matches can fill remaining slots, with at most one passage per source file. Search opens an existing index read-only; it does not create or rebuild one.

Override the index location with `--db`; repeat `--root` when indexing more than one directory.

## Test

Run the full suite from the repository root (`E:\dev\kestrel` on this PC):

```powershell
python -m unittest discover -s tests -v
```

The suite includes subprocess-level live checks. From the parent folder `E:\dev`, run only those with:

```powershell
python -m unittest discover -s .\kestrel\tests -p "test_live_cli.py" -v
```

On Windows, that live check also runs the fixed read-only process query; it stores only the process count in its temporary test database.

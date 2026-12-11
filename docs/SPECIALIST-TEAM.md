# Kestrel specialist-team trial

Kestrel is one terminal assistant, not a collection of continuously running models. The coordinator owns the user's request. Narrow specialists return evidence; a verifier checks it before the coordinator reports a result. Only an eventual user-approved runner can execute fixed capabilities; specialist messages cannot grant permissions. No agent can give itself new tools.

Run the synthetic trial:

```powershell
python -m kestrel.team_trial diagnose
python -m kestrel.team_trial desktop-demo
python -m kestrel.team_trial diagnose --missing-evidence
```

This is a deterministic routing and handoff test. It only uses synthetic records, does not call a model, does not connect the existing diagnostic or GUI drafts, and does not interact with Windows. It shows what each specialist saw, evidence IDs, who received them, and whether the verifier accepted the handoff. Unsupported requests or incomplete evidence go to human review.

Next integration: route common read-only intents without loading weights. Plug in cited local retrieval and separately reviewed diagnostic adapters. Put the heavier planner behind one shared, on-demand model, with a budget for tokens, memory, time and retries. Do not keep a copy of the model running for each specialist. Measure cold startup, time to first answer, total latency, peak memory, and task accuracy on representative hardware before changing model defaults.

# Kestrel diagnostic snapshot prototype

Run from the repository root:

```powershell
python -m kestrel.diagnostics --snapshot samples/diagnostics-synthetic.json
```

This opt-in tool reads only the specified at-most-64-KiB JSON file. It does not read live Windows APIs or files, invoke tools, write the input, call a model, generate commands, or apply fixes. It has no service, watcher, or background permission. The fixture is entirely synthetic.

Three supported sections: events (provider, event ID, age in minutes), services (label, status, start mode), and disks (label, free MiB, total MiB). Unknown fields and unbounded input are rejected. Output separates numbered observations from possible issues, the evidence IDs for each, limits on inference, and a short read-only next check. Neither a recent error nor a stopped service is necessarily causal. Below 10% free space is a prototype heuristic, not proof of the reported symptom.

Next before any integration: native Windows 5.1 test with explicitly approved, fixed read-only adapters and minimal evidence. This draft has synthetic Linux subprocess tests only.

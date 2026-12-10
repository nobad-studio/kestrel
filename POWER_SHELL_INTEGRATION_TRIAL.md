# Windows planning integration trial

Run from the repository root:

```
python tools/plan_integration_trial.py
```

The fixture plans go through the real Kestrel CLI in a fresh temporary directory; no normal task database is accessed. The trial checks the exit code, durable disposition and step order, and verifies that accepted/refused submissions create no tool-run records. Invalid shapes never initialize a task database. The 25 cases exercise proposed observations, timed and multi-step ordering, protected apps, named versus unnamed close targets, the minimum CPU baseline, temporary-file scope, and malformed/unknown actions.

**Scope.** A passing trial means the fixed fixture plans matched the dry-run contract. It does not measure LLM quality, validate OS behavior, detect arbitrary effects outside the Kestrel journal, or certify Windows compatibility. The timing is CLI wall time including process startup and local journal work, not model latency. A blocked decision is distinct from a parser rejection; neither executes. This trial does not call the live probe subcommands.

## PowerShell compatibility gate for future fixed handlers

- Windows PowerShell ISE is a graphical host for Windows PowerShell 5.1, not PowerShell 7 and not a newer command set. Target Windows PowerShell 5.1 explicitly if a future handler needs it; test unattended execution separately from a host-specific UI.
- Avoid PowerShell 7-only syntax such as pipeline chain operators `&&` and `||` in a 5.1 handler. Success should be checked at the process and action levels; accepting a typed plan is not verification of a Windows change.
- Use a reviewed handler for each capability, with explicit argument validation and fail-closed handling when modules, privileges or host behavior differ. Do not pass model-generated source code to a shell. Test native exit codes, Unicode/paths with spaces, errors/timeouts, and before/after observations with disposable fixtures on an isolated Windows runner before any live integration. No real actions are enabled by this trial.

References: [Microsoft's Windows PowerShell ISE documentation](https://learn.microsoft.com/en-us/powershell/scripting/windows-powershell/ise/introducing-the-windows-powershell-ise) and [pipeline chain operators](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pipeline_chain_operators).

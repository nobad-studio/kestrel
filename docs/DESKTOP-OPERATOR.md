# Kestrel desktop operator: GUI handoff trial

Kestrel stays terminal-first. This tracks a separate capability for inspecting and operating a Windows application's UI. A trial only models the control boundary, not live screen capture or clicks.

```powershell
python -m kestrel.gui_trial normal
python -m kestrel.gui_trial stale
python -m kestrel.gui_trial protected
```

The toy app exposes a text field. The trial inspects it, rechecks the same window and control before any simulated action, records one typed change and verifies the result. Sensitive screens, missing controls, stale state and unverifiable results return a distinct human-handoff status with no real input. No transcripts, screenshots, text from host apps, or user clipboard contents are read or saved.

## Path to Windows

1. Implement native UI Automation observation for one approved app and window, using accessibility roles, control IDs, and supported patterns rather than screen coordinates. Summarize visible state and recheck against focus changes.
2. Add one live action in a disposable Windows demo app after consent and native tests: set a known text field via a supported Value pattern. Stop when the window changes, the user takes control, a modal interrupts, or the postcondition fails. Do not retry blindly.
3. Add a visible handoff showing the current app and the required user decision, then explicitly verify before resuming. Authentication, passcodes, UAC, unapproved apps, deletes, and external submissions are outside the routine path. Give a clear way to stop the agent.
4. For larger workflows, compose individually reviewed UI tasks with bounded steps and postconditions. Use screenshots only when needed, scoped to the target window and not retained by default. No generic shell option or unrestricted desktop fallback. Use simple UIA first to preserve resources.

Reference: [Microsoft UI Automation control patterns](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview).

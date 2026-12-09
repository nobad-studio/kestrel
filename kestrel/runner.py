from __future__ import annotations

from .plan import Plan
from .policy import SafetyPolicy
from .store import TaskRecord, TaskStore


class DryRunRunner:
    """Safety-checks, persists, and reports plans without executing Windows actions."""

    def __init__(self, store: TaskStore, policy: SafetyPolicy | None = None) -> None:
        self.store = store
        self.policy = policy or SafetyPolicy()

    def submit(self, request: str, plan: Plan) -> TaskRecord:
        if not request.strip():
            raise ValueError("request must not be empty")
        if len(request) > 4000 or "\x00" in request:
            raise ValueError("request is invalid or too long")

        decision = self.policy.assess(request, plan)
        return self.store.record(request.strip(), plan, decision)

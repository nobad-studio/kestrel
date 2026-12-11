"""Model the Kestrel specialist handoff with deterministic, side-effect-free fixtures."""
import argparse
import json
from dataclasses import asdict, dataclass

ROUTES = {
    "lookup": ("knowledge", "verify"),
    "diagnose": ("diagnostics", "knowledge", "verify"),
    "desktop-demo": ("desktop", "verify"),
}
FIXTURES = {
    "knowledge": "Matched a pinned synthetic handbook excerpt.",
    "diagnostics": "Read a synthetic event record; root cause is not established.",
    "desktop": "Reviewed a simulated control and its expected postcondition; no input sent.",
}


@dataclass(frozen=True)
class Handoff:
    sender: str
    receiver: str
    intent: str
    evidence_ids: tuple


def run(intent, *, missing_evidence=False):
    trail, evidence = [], {}
    if intent not in ROUTES:
        return {"status": "human_review", "reason": "unsupported or sensitive request",
                "evidence": evidence, "handoffs": trail, "model_calls": 0, "live_actions": 0}
    parent = "coordinator"
    needs = ROUTES[intent]
    for role in needs:
        trail.append(asdict(Handoff(parent, role, intent, tuple(evidence))))
        if role == "verify":
            expected = set(needs) - {"verify"}
            if {item["specialist"] for item in evidence.values()} != expected:
                return {"status": "human_review", "reason": "missing specialist evidence",
                        "evidence": evidence, "handoffs": trail, "model_calls": 0, "live_actions": 0}
            trail.append(asdict(Handoff(role, "coordinator", intent, tuple(evidence))))
            return {"status": "verified_simulation", "reason": "all required evidence available",
                    "evidence": evidence, "handoffs": trail, "model_calls": 0, "live_actions": 0}
        if not (missing_evidence and role == needs[0]):
            evidence[f"E{len(evidence) + 1}"] = {"specialist": role, "note": FIXTURES[role],
                                               "source": "synthetic"}
        parent = role
    raise AssertionError("route must end in verification")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intent", choices=[*ROUTES, "unsupported"])
    parser.add_argument("--missing-evidence", action="store_true")
    args = parser.parse_args(argv)
    result = run(args.intent, missing_evidence=args.missing_evidence)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "verified_simulation" else 3


if __name__ == "__main__":
    raise SystemExit(main())

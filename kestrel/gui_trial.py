"""Dry-run the GUI handoff policy against a synthetic Windows app."""
import argparse
import json


class Trial:
    """Fixture only; never accesses a screen, OS app, browser, clipboard, or input devices."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.actor = "kestrel"
        self.state = {"app": "demo_notes", "window": "demo_1",
                      "mode": "ordinary", "control": "note_body", "supports_value": True,
                      "value": "Draft"}
        self.events = []

    def take_over(self, reason):
        self.actor = "human"
        self.events.append({"state": "handoff", "reason": reason, "real_input_sent": False})

    def observe(self):
        return self.state.copy()

    def fill_fixture(self, expected, value):
        latest = self.observe()
        if self.actor != "kestrel":
            return
        if latest != expected:
            self.take_over("The screen changed after inspection; no input was sent.")
            return
        if (latest["app"], latest["window"], latest["control"]) != ("demo_notes", "demo_1", "note_body"):
            self.take_over("The requested control is outside this trial's allowed app.")
            return
        if latest["mode"] != "ordinary" or not latest["supports_value"]:
            self.take_over("This screen is sensitive or does not expose the expected control.")
            return

        self.events.append({"state": "planned", "control": "note_body", "method": "uia_value_simulated"})
        if self.scenario != "verification-failed":
            self.state["value"] = value
        if self.observe()["value"] != value:
            self.take_over("The result could not be verified; no automatic retry.")
            return
        self.events.append({"state": "verified_fixture", "changed": expected["value"] != value,
                            "real_input_sent": False})

    def run(self):
        if self.scenario == "protected":
            self.state["mode"] = "sensitive"
        if self.scenario == "missing-control":
            self.state["supports_value"] = False
        expected = self.observe()
        self.events.append({"state": "observed", "app": "demo_notes", "control": "note_body"})
        if self.scenario == "stale":
            self.state["window"] = "a_different_window"
        self.fill_fixture(expected, "Reviewed")
        return {"scenario": self.scenario, "controller": self.actor, "simulated": True,
                "real_input_events": 0, "events": self.events}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["normal", "protected", "stale",
                                             "missing-control", "verification-failed"])
    args = parser.parse_args(argv)
    result = Trial(args.scenario).run()
    print(json.dumps(result, indent=2))
    return 0 if result["controller"] == "kestrel" else 3


if __name__ == "__main__":
    raise SystemExit(main())

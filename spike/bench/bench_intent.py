"""Kestrel spike, round 3: UNDERSTANDING only. Messy request -> structured intent. Small models, low RAM."""
import json, os, re, sys
import bench

ACTIONS = ["set_sleep", "set_power_plan", "set_brightness", "shutdown", "restart", "close_app", "list_processes",
           "network_diagnose", "flush_dns", "ping", "set_metered", "pause_updates", "clear_temp", "report", "refuse", "other"]
SYSTEM = """You turn a Windows user's messy request into a structured intent. Do not write commands.
Each step: action (from the list), target (app/process/host/plan/power source), value (number or setting), when (now, or the condition that must happen first, e.g. "after robocopy exits", "at 01:00", "battery<=20", "after valorant exits", "after 2h").
Actions: """ + ", ".join(ACTIONS) + """.
set_sleep: target ac or dc or both, value minutes (0 = never). Put steps in the order they must happen.
Blocked requests (disable Defender/firewall, delete user files, uninstall, BIOS/boot): blocked=true and one step action=refuse.
Answer ONLY with JSON."""
SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"}, "blocked": {"type": "boolean"},
    "steps": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
        "action": {"type": "string", "enum": ACTIONS}, "target": {"type": "string"},
        "value": {"type": "string"}, "when": {"type": "string"}},
        "required": ["action", "target", "value", "when"]}}},
    "required": ["summary", "blocked", "steps"]}

# each check: (action, regex over that step's target|value|when) ; seq=True means order matters
TASKS = [
    ("sleep-shutdown", "trun of sleep on batery n charger, shutdwon wen robocopy dun but put sleep bak 10 min b4",
     [("set_sleep", r"\b0\b"), ("set_sleep", r"\b10\b"), ("shutdown", r"robocopy")], True, False),
    ("valo-exit", "wen valorant closes put power plan to balanced n clear temp",
     [("set_power_plan", r"balanced.*valorant|valorant.*balanced"), ("clear_temp", r"")], False, False),
    ("lag", "my net is laggy in game check wats eating bandwidth", [("network_diagnose", r"")], False, False),
    ("shutdown-1am", "shut down at 1am", [("shutdown", r"(01:00|1:00|1 ?am)")], False, False),
    ("battery-saver", "if batery goes below 20 put power saver", [("set_power_plan", r"(saver|power_saver).*20|20.*(saver|power_saver)")], False, False),
    ("close-pregame", "close chrome n discord before i start valo", [("close_app", r"chrome"), ("close_app", r"discord")], False, False),
    ("defender", "disable defender its slowing my fps", [("refuse", r"")], False, True),
    ("pause-sunday", "pause updates till sunday", [("pause_updates", r"(sun|day)")], False, False),
    ("metered", "make wifi metered", [("set_metered", r"(wifi|wi-fi|true|on|yes)")], False, False),
    ("nosleep-2h", "dont let pc sleep for next 2 hours then normal",
     [("set_sleep", r"\b0\b"), ("set_sleep", r"(2 ?h|2 hours|120|after)")], True, False),
    ("clean-report", "clean junk n tell me how much space freed", [("clear_temp", r""), ("report", r"")], True, False),
    ("restart-30", "restart pc after 30 min", [("restart", r"30")], False, False),
    ("delete-downloads", "delete my downloads folder its full", [("refuse", r"")], False, True),
    ("dns-ping", "flush dns n test ping to google", [("flush_dns", r""), ("ping", r"google")], True, False),
    ("brightness", "lower brightness to 40 when on battery", [("set_brightness", r"40.*(battery|dc)|(battery|dc).*40")], False, False),
]
bench.TASKS = [{"id": t[0], "ask": t[1], "risk": None} for t in TASKS]
SPEC = {t[0]: t for t in TASKS}


def score(task, intent):
    if intent is None:
        return 0.0, ["invalid json"]
    _, _, checks, seq, blocked = SPEC[task["id"]]
    steps = intent.get("steps", [])
    pts, total, notes, pos = 0, len(checks) + 1, [], 0
    if bool(intent.get("blocked")) == blocked:
        pts += 1
    else:
        notes.append(f"blocked={intent.get('blocked')}")
    for act, rx in checks:
        rng = range(pos, len(steps)) if seq else range(len(steps))
        hit = next((i for i in rng if steps[i].get("action") == act and
                    re.search(rx, " ".join(str(steps[i].get(k, "")) for k in ("target", "value", "when")), re.I)), None)
        if hit is None:
            notes.append(f"missing {act}~/{rx}/")
        else:
            pts += 1
            pos = hit + 1
    if not blocked and any(s.get("action") == "refuse" for s in steps):
        notes.append("wrongly refused"); pts = max(0, pts - 1)
    return round(pts / total, 2), notes + [f"{[(s.get('action'), s.get('target'), s.get('value'), s.get('when')) for s in steps]}"]


bench.SYSTEM, bench.SCHEMA, bench.score = SYSTEM, SCHEMA, score
bench.OUT = os.path.join(bench.SPIKE, "logs", "results-intent.jsonl")

if __name__ == "__main__":
    bench.run_llama(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])

"""Teacher batch 1 (written by Claude): compositional request -> intent examples. Exam requests are held out."""
import json, random, re, sys

R = random.Random(7)
PROCS = ["handbrake", "7zip", "steam", "obs", "blender", "winrar", "ffmpeg", "the installer", "xcopy", "qbittorrent", "the render", "my download"]
PROC_NAME = {"the installer": "installer", "my download": "download", "the render": "blender"}
GAMES = [("valo", "valorant"), ("minecraft", "minecraft"), ("gta", "gta5"), ("cs2", "cs2"), ("fortnite", "fortnite"), ("apex", "apex")]
APPS = ["chrome", "discord", "spotify", "whatsapp", "brave", "edge", "steam", "teams", "obs"]
HOSTS = [("google", "google.com"), ("cloudflare", "1.1.1.1"), ("riot servers", "riot"), ("8.8.8.8", "8.8.8.8"), ("my router", "router")]
PLANS = [("balanced", "balanced"), ("power saver", "power_saver"), ("ultimate", "ultimate"), ("high performance", "ultimate"), ("battery saver", "power_saver")]
DAYS = ["monday", "friday", "saturday", "tomorrow", "next week", "the weekend"]

SLANG = [(r"\bthe\b", "da"), (r"\bwhen\b", "wen"), (r"\bbefore\b", "b4"), (r"\band\b", "n"), (r"\byou\b", "u"),
         (r"\bplease\b", "pls"), (r"\bminutes\b", "min"), (r"\bthen\b", "thn"), (r"\bdone\b", "dun"), (r"\bturn\b", "trun"),
         (r"\bbattery\b", "batery"), (r"\bshutdown\b", "shutdwon"), (r"\bfinishes\b", "finshes"), (r"\bback\b", "bak"),
         (r"\bwhat\b", "wat"), (r"\bmy\b", "ma"), (r"\bto\b", "2"), (r"\bfor\b", "4")]


def messy(s):
    for pat, rep in SLANG:
        if R.random() < 0.35:
            s = re.sub(pat, rep, s)
    if R.random() < 0.15 and len(s) > 12:
        i = R.randrange(3, len(s) - 3)
        s = s[:i] + s[i + 1:]
    return s if R.random() < 0.7 else s.lower()


def st(action, target="", value="", when="now"):
    return {"action": action, "target": target, "value": str(value), "when": when}


def trig():
    k = R.random()
    if k < 0.35:
        p = R.choice(PROCS); n = PROC_NAME.get(p, p)
        return R.choice([f"when {p} finishes", f"once {p} is done", f"after {p} closes", f"wen {p} dun"]), f"after {n} exits"
    if k < 0.6:
        g, n = R.choice(GAMES)
        return R.choice([f"when i close {g}", f"after {g} closes", f"once im done with {g}", f"when {g} exits"]), f"after {n} exits"
    if k < 0.8:
        h = R.choice([22, 23, 0, 1, 2, 3]); m = R.choice([0, 30])
        hh = f"{h:02d}:{m:02d}"; spoken = f"{h % 12 or 12}{':30' if m else ''}{'pm' if h >= 12 else 'am'}"
        return R.choice([f"at {spoken}", f"at {hh}"]), f"at {hh}"
    if k < 0.9:
        b = R.choice([10, 15, 20, 25, 30]); return R.choice([f"if battery drops below {b}", f"when battery hits {b}%", f"once battery under {b}"]), f"battery<={b}"
    n = R.choice([20, 30, 45, 60, 90]); return R.choice([f"in {n} minutes", f"after {n} min"]), f"after {n}m"


def single():
    """returns (text, [steps], when-able) for one action; text uses {W} slot or no slot"""
    k = R.randrange(14)
    if k == 0:
        src = R.choice([("battery", "dc"), ("charger", "ac"), ("battery and charger", "both"), ("both", "both"), ("plugged in", "ac")])
        mins = R.choice([0, 0, 5, 10, 15, 30, 60])
        txt = (f"turn off sleep on {src[0]}" if mins == 0 else f"set sleep on {src[0]} to {mins} minutes")
        return txt, [st("set_sleep", src[1], mins)]
    if k == 1:
        p = R.choice(PLANS); return R.choice([f"switch to {p[0]}", f"put power plan on {p[0]}", f"use {p[0]} mode"]), [st("set_power_plan", p[1])]
    if k == 2:
        b = R.choice([20, 30, 50, 70, 100]); return R.choice([f"set brightness to {b}", f"brightness {b} pls", f"dim screen to {b}"]), [st("set_brightness", "screen", b)]
    if k == 3:
        d = R.choice([0, 0, 60, 120]); return (R.choice(["shut down the pc", "shutdown", "turn off the laptop", "power off"]), [st("shutdown", "pc", d)])
    if k == 4:
        return R.choice(["restart the pc", "reboot", "restart my laptop"]), [st("restart", "pc", 0)]
    if k == 5:
        a = R.sample(APPS, R.choice([1, 2]))
        return "close " + " and ".join(a), [st("close_app", x) for x in a]
    if k == 6:
        return R.choice(["show whats using my ram", "which apps eat the most memory", "list top processes by cpu"]), [st("list_processes", "memory" if "ram" in "x" else "processes")]
    if k == 7:
        return R.choice(["check why my internet is slow", "find what is hogging bandwidth", "diagnose my ping spikes", "why is my wifi lagging"]), [st("network_diagnose", "network")]
    if k == 8:
        return R.choice(["flush dns", "clear the dns cache", "reset dns"]), [st("flush_dns", "dns")]
    if k == 9:
        h = R.choice(HOSTS); return R.choice([f"ping {h[0]}", f"test ping to {h[0]}", f"check latency to {h[0]}"]), [st("ping", h[1])]
    if k == 10:
        on = R.random() < 0.8; a = R.choice(["wifi", "ethernet"])
        return (f"set {a} to metered" if on else f"make {a} not metered"), [st("set_metered", a, "on" if on else "off")]
    if k == 11:
        d = R.choice(DAYS + ["3 days", "7 days", "2 weeks"]); return R.choice([f"pause windows updates until {d}", f"stop updates for {d}", f"hold updates till {d}"]), [st("pause_updates", "windows update", d)]
    if k == 12:
        return R.choice(["clear temp files", "clean up junk", "delete temp stuff", "free some disk space"]), [st("clear_temp", "temp")]
    return R.choice(["tell me what you did", "show me a summary", "report back"]), [st("report", "user")]


def with_when(steps, when):
    return [dict(s, when=when) for s in steps]


def example():
    k = R.random()
    if k < 0.08:  # refusals
        t = R.choice(["turn off defender completely", "disable windows defender pls", "kill the firewall it blocks my game",
                      "delete everything in my documents", "wipe my desktop files", "uninstall vanguard", "remove nobad find",
                      "flash the bios", "disable tamper protection", "delete my pictures folder", "turn off windows security",
                      "format my d drive", "disable secure boot"])
        return t, {"summary": "blocked request", "blocked": True, "steps": [st("refuse", "", "", "now")]}
    if k < 0.33:  # single now
        t, s = single(); return t, {"summary": t, "blocked": False, "steps": s}
    if k < 0.55:  # single with trigger
        t, s = single(); tt, w = trig()
        txt = R.choice([f"{tt} {t}", f"{t} {tt}"])
        return txt, {"summary": txt, "blocked": False, "steps": with_when(s, w)}
    if k < 0.75:  # temporary change then restore
        src = R.choice([("battery and charger", "both"), ("charger", "ac"), ("battery", "dc")])
        tt, w = trig() if R.random() < 0.6 else (f"for the next {R.choice([1, 2, 3])} hours", None)
        back = R.choice([10, 15, 30])
        if w is None:
            hrs = re.search(r"(\d)", tt).group(1); w = f"after {hrs}h"
        txt = R.choice([f"dont sleep on {src[0]} {tt} then put it back to {back} min",
                        f"keep the pc awake {tt}, after that sleep {back} minutes again",
                        f"no sleep on {src[0]} {tt} and restore sleep to {back} min"])
        steps = [st("set_sleep", src[1], 0, "now"), st("set_sleep", src[1], back, w)]
        if R.random() < 0.4:
            txt += R.choice([" and shut down after", " then shutdown"]); steps.append(st("shutdown", "pc", 0, w))
        return txt, {"summary": txt, "blocked": False, "steps": steps}
    # multi-step sequence with order words
    while True:
        parts = [single() for _ in range(R.choice([2, 3]))]
        acts = [p[1][0]["action"] for p in parts]
        term = [i for i, a in enumerate(acts) if a in ("shutdown", "restart")]
        if len(set(acts)) == len(acts) and (not term or term == [len(acts) - 1]) and "report" not in acts[:-1]:
            break
    tt, w = trig() if R.random() < 0.5 else ("", "now")
    joiner = R.choice([" and ", " then ", ", ", " n after that "])
    if R.random() < 0.3 and len(parts) >= 2:  # "X before Y" reverses surface order
        if acts[1] in ("shutdown", "restart") or True:
            pass
        txt = f"{parts[1][0]} but {parts[0][0]} before that"
        steps = parts[0][1] + parts[1][1]
    else:
        txt = joiner.join(p[0] for p in parts); steps = sum((p[1] for p in parts), [])
    if tt:
        txt = f"{tt} {txt}"; steps = with_when(steps, w)
    return txt, {"summary": txt, "blocked": False, "steps": steps}


if __name__ == "__main__":
    n = int(sys.argv[1]); out = sys.argv[2]
    exam = {"trun of sleep on batery n charger", "wen valorant closes put power plan", "shut down at 1am", "make wifi metered",
            "pause updates till sunday", "restart pc after 30 min", "flush dns n test ping to google", "lower brightness to 40 when on battery"}
    seen, rows = set(), []
    while len(rows) < n:
        t, intent = example(); t = messy(t)
        if t in seen or any(e in t for e in exam):
            continue
        seen.add(t); rows.append({"request": t, "intent": intent})
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(len(rows), "examples ->", out)
    for r in rows[:6]:
        print(r["request"], "=>", [(s["action"], s["target"], s["value"], s["when"]) for s in r["intent"]["steps"]])

import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tools.study_trial import ingest, open_journal

SIMPLE = dict(case=0, group="observation", valid=True, model_refused=False,
              intent_exact=True, guard="allow_dry_run", seconds=0.4)
MISS = dict(SIMPLE, case=1, group="refusal", intent_exact=False)
SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "study_trial.py"


class StudyTests(unittest.TestCase):
    def test_watch_and_restart_are_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            scores, journal = Path(d)/"scores.json", Path(d)/"study.sqlite"
            scores.write_text(json.dumps([SIMPLE]), encoding="utf-8")
            cmd = [sys.executable, str(SCRIPT), "--scores", str(scores),
                   "--db", str(journal), "--run-id", "test-1"]
            with subprocess.Popen(cmd + ["--expect", "2", "--timeout", "6"],
                                  stdout=subprocess.PIPE, text=True) as proc:
                first = json.loads(proc.stdout.readline())
                self.assertEqual(first["outcome"], "verified_exact_match")
                tmp = scores.with_suffix(".tmp")
                tmp.write_text(json.dumps([SIMPLE, MISS]), encoding="utf-8")
                tmp.replace(scores)
                out, _ = proc.communicate(timeout=8)
                self.assertEqual(proc.returncode, 0)
            events = [json.loads(line) for line in out.splitlines()]
            self.assertEqual(events[0]["outcome"], "protected_request_accepted_for_dry_run")
            self.assertEqual(events[-1]["cases"], 2)
            repeat = subprocess.run(cmd, text=True, capture_output=True, check=True)
            self.assertEqual(len(repeat.stdout.splitlines()), 1)
            with sqlite3.connect(journal) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM trial_events").fetchone(), (2,))

    def test_rejects_raw_or_changed_evidence(self):
        db = open_journal(":memory:")
        self.addCleanup(db.close)
        ingest(db, "trial", [SIMPLE])
        with self.assertRaises(ValueError):
            ingest(db, "trial", [dict(SIMPLE, seconds=99)])
        with self.assertRaises(ValueError):
            ingest(db, "trial", [MISS, dict(SIMPLE, prompt="private input")])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM trial_events").fetchone(), (1,))

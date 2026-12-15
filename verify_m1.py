"""Offline integration checks. Only the Codex Extractor response is a fixture."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import dt


SOURCE = Path(__file__).resolve().with_name("dt.py")
SESSION = "fixture-task-001"
REASON = "Retain cents so the report matches the source invoice."
FILE = "invoice.py"


class M1(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="DecisionTrace 검증 ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-b", "main")
        self.git("config", "user.name", "M1 Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgSign", "false")
        (self.root / FILE).write_text("total = int(price)\n", encoding="utf-8")
        self.git("add", FILE)
        self.git("commit", "-m", "Baseline")
        self.cli("init")

    def execute(self, args, data=None, ok=True):
        process = subprocess.run(args, cwd=self.root, input=data, capture_output=True,
                                 encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(process.returncode == 0, ok, process.stdout + process.stderr)
        return process.stdout.strip() if ok else process.stderr.strip()

    def git(self, *args, ok=True):
        return self.execute(["git", *args], ok=ok)

    def cli(self, *args, data=None, ok=True):
        return self.execute([sys.executable, str(SOURCE), *args], data=data, ok=ok)

    def prepare(self, prompt=REASON, changed="total = round(price, 2)\n"):
        self.cli("start", SESSION, "--reason", prompt, "--by", "user")
        (self.root / FILE).write_text(changed, encoding="utf-8")
        self.git("add", FILE)
        self.cli("finish", SESSION)

    def extract(self, answer=None):
        actual_run = subprocess.run

        def fake_codex(command, **kwargs):
            if command[0] != "codex":
                return actual_run(command, **kwargs)
            self.assertIn("read-only", command)
            self.assertIn("--ephemeral", command)
            self.assertEqual(command[-1], "-")
            schema_path = Path(command[command.index("--output-schema") + 1])
            self.assertIs(json.loads(schema_path.read_text(encoding="utf-8"))["additionalProperties"], False)
            self.sent = json.loads(kwargs["input"].decode("utf-8").split("\n\n", 1)[1])
            eligible = self.sent["eligible_why_event_ids"]
            output = answer if answer is not None else {
                "why": REASON, "event_id": eligible[0], "quote": REASON,
                "what": "Round the total to two decimal places.",
            }
            output_path = Path(command[command.index("--output-last-message") + 1])
            output_path.write_text(json.dumps(output), encoding="utf-8")
            thread = json.dumps({"type": "thread.started", "thread_id": "fixture-extractor"})
            return subprocess.CompletedProcess(command, 0, stdout=thread.encode(), stderr=b"")

        output = io.StringIO()
        with (
            patch.object(Path, "cwd", return_value=self.root),
            patch("subprocess.run", side_effect=fake_codex),
            redirect_stdout(output),
        ):
            result = dt.main(["extract", SESSION, "--allow-send"])
        self.assertEqual(result, 0)
        return output.getvalue().strip()

    def approve_and_stage(self, decision_id):
        self.cli("approve", decision_id, "--reviewer", "fixture-reviewer")
        self.git("add", f"{dt.RECORDS.as_posix()}/{decision_id}.yaml")

    def test_init_is_idempotent_and_preserves_existing_hooks(self):
        hook = self.root / ".git" / "hooks" / "commit-msg"
        content = hook.read_text(encoding="utf-8")
        self.cli("init")
        self.assertEqual(hook.read_text(encoding="utf-8"), content)
        local = "#!/bin/sh\nexit 0\n"
        hook.write_text(local, encoding="utf-8")
        self.assertIn("existing commit-msg hook", self.cli("init", ok=False))
        self.assertEqual(hook.read_text(encoding="utf-8"), local)

    def test_capture_mask_and_outbound_request(self):
        self.prepare(REASON + ' password="fixture-only secret"')
        self.assertEqual(self.cli("sessions"), f"{SESSION} finished")
        decision_id = self.extract()
        events = list((self.root / ".git" / "decisiontrace" / "events").rglob("Work*.json"))
        self.assertEqual(len(events), 2)
        self.assertNotIn("fixture-only", "".join(path.read_text(encoding="utf-8") for path in events))
        self.assertIn("[REDACTED]", json.dumps(self.sent))
        self.assertNotIn("fixture-only", json.dumps(self.sent))
        record = json.loads(self.cli("show", decision_id))
        self.assertEqual(record["status"], "draft")
        self.assertEqual(record["why"]["evidence"]["quote"], REASON)
        self.assertEqual(record["extractor"]["thread_id"], "fixture-extractor")

    def test_outbound_diff_secret_is_masked(self):
        self.prepare(changed="password = 'fixture-diff secret'\n")
        self.extract()
        self.assertNotIn("fixture-diff", self.sent["staged_diff"])
        self.assertIn("[REDACTED]", self.sent["staged_diff"])

    def test_absent_or_invented_why_is_na(self):
        self.prepare("Update the rounding.")
        decision_id = self.extract({"why": "Invented reason", "event_id": "E-unknown",
                                    "quote": "Invented reason", "what": "Change rounding."})
        record = json.loads(self.cli("show", decision_id))
        self.assertEqual(record["why"], {"text": "N/A", "label": "unavailable", "evidence": None})

    def test_opt_in_is_required(self):
        self.prepare()
        self.assertIn("--allow-send", self.cli("extract", SESSION, ok=False))
        self.assertFalse((self.root / dt.RECORDS).exists())

    def test_draft_approval_and_real_git_trailer(self):
        self.prepare()
        decision_id = self.extract()
        self.approve_and_stage(decision_id)
        self.assertEqual(json.loads(self.cli("show", decision_id))["review"]["by"], "fixture-reviewer")
        self.assertEqual(self.cli("extract", SESSION), f"{decision_id} (existing)")
        self.git("commit", "-m", "Round invoice total")
        trailer = self.git("log", "-1", "--format=%(trailers:key=Decision-Id)")
        self.assertEqual(trailer, f"Decision-Id: {decision_id}")
        self.git("cat-file", "-e", f"HEAD:{dt.RECORDS.as_posix()}/{decision_id}.yaml")
        self.assertEqual(self.git("status", "--porcelain"), "")
        print(f"FIXTURE_SESSION={SESSION} -> draft -> approved -> {trailer}", flush=True)
        print(f"FIXTURE_CHANGE_COMMIT={self.git('rev-parse', 'HEAD')}", flush=True)

    def test_draft_cannot_be_linked(self):
        self.prepare()
        decision_id = self.extract()
        self.git("add", f"{dt.RECORDS.as_posix()}/{decision_id}.yaml")
        self.assertIn("Approve the decision", self.git("commit", "-m", "Draft", ok=False))

    def test_diff_change_invalidates_link(self):
        self.prepare()
        decision_id = self.extract()
        self.approve_and_stage(decision_id)
        (self.root / FILE).write_text("total = 0\n", encoding="utf-8")
        self.git("add", FILE)
        self.assertIn("no longer matches", self.git("commit", "-m", "Changed", ok=False))

    def test_changes_after_finish_cannot_reuse_the_session(self):
        self.prepare()
        (self.root / FILE).write_text("total = 0\n", encoding="utf-8")
        self.git("add", FILE)
        self.assertIn("Codex task snapshot", self.cli("extract", SESSION, "--allow-send", ok=False))

    def test_dirty_repository_cannot_start(self):
        (self.root / FILE).write_text("changed already\n", encoding="utf-8")
        self.assertIn("clean repository", self.cli("start", SESSION, ok=False))

    def test_finish_requires_staging_the_task(self):
        self.cli("start", SESSION, "--reason", REASON)
        (self.root / FILE).write_text("changed but not staged\n", encoding="utf-8")
        self.assertIn("Stage the task", self.cli("finish", SESSION, ok=False))

    def test_tampered_record_cannot_be_linked(self):
        self.prepare()
        decision_id = self.extract()
        self.approve_and_stage(decision_id)
        relative = dt.RECORDS / f"{decision_id}.yaml"
        record = json.loads((self.root / relative).read_text(encoding="utf-8"))
        record["what"]["text"] = "Changed after review."
        (self.root / relative).write_text(json.dumps(record), encoding="utf-8")
        self.git("add", relative.as_posix())
        self.assertIn("changed since approval", self.git("commit", "-m", "Tampered", ok=False))


if __name__ == "__main__":
    print("MODE=OFFLINE_FIXTURES (Codex Extractor response stubbed)", flush=True)
    print("MVP_COMMIT=" + subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=SOURCE.parent, text=True).strip(), flush=True)
    print("PYTHON=" + sys.version.split()[0], flush=True)
    print("GIT=" + subprocess.check_output(["git", "--version"], text=True).strip(), flush=True)
    unittest.main(verbosity=2)

"""Characterize M1 boundary behavior using isolated, synthetic Git repositories."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent


import dt
from score_m1 import is_linked
from verify_m1 import FILE, REASON, SESSION, M1


class Boundaries(M1):
    def approved_commit(self):
        self.prepare()
        decision = self.extract()
        self.approve_and_stage(decision)
        self.git("commit", "-m", "Verified change")
        return decision

    def other_change(self):
        other = self.root / "separate.txt"
        other.write_text("Synthetic independent edit\n", encoding="utf-8")
        self.git("add", other.name)
        self.git("commit", "-m", "Independent change")

    def assert_link(self, decision, expected):
        linked = is_linked(self.root, {
            "change_commit": self.git("rev-parse", "HEAD"),
            "decision_id": decision,
            "session_id": SESSION,
        })
        self.assertIs(linked, expected)

    def boundary_masking_patterns_and_limit(self):
        samples = (
            ('password="example passphrase"', "example passphrase"),
            ("Authorization: Bearer demo.bearer.token", "demo.bearer.token"),
            ("token: " + "ghp_" + "X" * 24, "ghp_" + "X" * 24),
            ("sample=" + "AKIA" + "A" * 16, "AKIA" + "A" * 16),
            ("-----BEGIN " + "PRIVATE KEY-----\nexample-private-data\n-----END " + "PRIVATE KEY-----",
             "example-private-data"),
        )
        for original, test_value in samples:
            with self.subTest(pattern=original.split()[0]):
                self.assertNotIn(test_value, dt.mask(original))
                self.assertIn("[REDACTED]", dt.mask(original))
        opaque = "sample=unlabeled-example-value"
        self.assertEqual(dt.mask(opaque), opaque)
        print("MASKING=5 known patterns redacted; one unlabeled value retained", flush=True)

    def boundary_partially_staged_file(self):
        self.cli("start", SESSION, "--reason", REASON)
        file = self.root / FILE
        file.write_text("total = round(price, 2)\n", encoding="utf-8")
        self.git("add", FILE)
        file.write_text("total = round(price, 2)\nprecision = 2\n", encoding="utf-8")
        self.assertIn("Stage the task", self.cli("finish", SESSION, ok=False))
        self.assertEqual(self.cli("sessions"), f"{SESSION} started")
        self.git("add", FILE)
        self.assertIn("WorkFinish files=1", self.cli("finish", SESSION))
        print("PARTIAL_STAGE=rejected; full stage=accepted", flush=True)

    def boundary_hook_bypass(self):
        self.prepare()
        decision = self.extract()
        self.git("add", (dt.RECORDS / f"{decision}.yaml").as_posix())
        self.assertIn("Approve the decision", self.git("commit", "-m", "Draft", ok=False))
        self.git("commit", "--no-verify", "-m", "Draft with hook disabled")
        self.assertEqual(self.git("log", "-1", "--format=%(trailers:key=Decision-Id)"), "")
        self.assert_link(decision, False)
        print("GIT_BYPASS=commit succeeds with hook disabled; link audit reports no link", flush=True)

    def boundary_amend(self):
        self.approved_commit()
        original = self.git("rev-parse", "HEAD")
        self.assertIn("Stage exactly one new Decision Record",
                      self.git("commit", "--amend", "--no-edit", ok=False))
        self.assertEqual(self.git("rev-parse", "HEAD"), original)
        print("AMEND=normal amend blocked; original commit preserved", flush=True)

    def boundary_nonconflicting_rebase(self):
        self.git("switch", "-c", "topic")
        decision = self.approved_commit()
        original = self.git("rev-parse", "HEAD")
        self.git("switch", "main")
        self.other_change()
        self.git("switch", "topic")
        self.git("rebase", "main")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), original)
        self.assert_link(decision, True)
        actual = dt.git(self.root, "diff", "--binary", "--no-ext-diff", "--no-textconv", "--no-renames",
                        "HEAD^", "HEAD", "--", ".", ":(exclude,top).decisiontrace/**")
        record = json.loads(self.git("show", f"HEAD:{dt.RECORDS.as_posix()}/{decision}.yaml"))
        self.assertEqual(dt.digest(actual), record["diff_sha256"])
        print("REBASE=nonconflicting replay preserves trailer and original approved diff hash", flush=True)

    def boundary_squash_with_additional_change(self):
        self.git("switch", "-c", "topic")
        self.approved_commit()
        self.other_change()
        self.git("switch", "main")
        self.git("merge", "--squash", "topic")
        self.assertIn("no longer matches",
                      self.git("commit", "-m", "Squashed changes", ok=False))
        print("SQUASH=commit blocked when the combined diff differs from the approved diff", flush=True)


if __name__ == "__main__":
    print("MODE=OFFLINE_BOUNDARY_CHECKS", flush=True)
    print("MVP_COMMIT=" + subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip(), flush=True)
    print("COMMAND=python -X utf8 verify_edges.py", flush=True)
    names = [name for name in dir(Boundaries) if name.startswith("boundary_")]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(Boundaries(name) for name in names))
    print(f"EXIT_CODE={0 if result.wasSuccessful() else 1}", flush=True)
    sys.exit(not result.wasSuccessful())

"""Offline integration suite for the CLI, review, audit and Git hook."""
import json
import sys
import unittest

import verify_m1 as core
from verify_edges import Boundaries
import dt


class Release(core.M1):
    def staged_test(self, *, assertion="self.assertEqual(2 + 2, 4)"):
        self.cli("start", core.SESSION, "--by", "user", "--reason", core.REASON)
        (self.root / "test_sum.py").write_text(
            "import unittest\nclass Sum(unittest.TestCase):\n"
            "    def test_sum(self):\n        " + assertion + "\n", encoding="utf-8")
        self.git("add", "test_sum.py")
        self.cli("finish", core.SESSION)
        return self.extract()

    def check_run(self, decision, ok=True):
        return self.cli("check", decision, "--requirement", "REQ-1",
                        "--test", "test_sum.Sum.test_sum", ok=ok)

    def release_rejection_with_reason(self):
        self.prepare()
        decision = self.extract()
        self.cli("reject", decision, "--reviewer", "local", "--reason", "Incorrect summary")
        record = json.loads(self.cli("show", decision))
        self.assertEqual(record["status"], "rejected")
        self.assertEqual(record["review"]["reason"], "Incorrect summary")
        self.cli("approve", decision, "--reviewer", "local", ok=False)
        self.git("add", f".decisiontrace/records/{decision}.yaml")
        self.assertIn("Approve the decision", self.git("commit", "-m", "Rejected", ok=False))

    def release_verify_staged_and_audit(self):
        decision = self.staged_test()
        (self.root / "test_sum.py").write_text("raise AssertionError()\n", encoding="utf-8")
        self.assertIn("PASS", self.check_run(decision))
        self.approve_and_stage(decision)
        self.git("commit", "-m", "Test the sum")
        result = self.cli("audit", "HEAD", "--strict")
        self.assertIn("LINK=approved", result)
        self.assertIn("REQUIREMENT=REQ-1 TEST_ID=test_sum.Sum.test_sum", result)

    def release_failed_test_blocks_approval(self):
        decision = self.staged_test(assertion="self.fail()")
        self.assertIn("Approval blocked", self.check_run(decision, ok=False))
        self.assertIn("failed test", self.cli("approve", decision, "--reviewer", "local", ok=False))

    def release_skipped_is_not_a_pass(self):
        decision = self.staged_test(assertion="self.skipTest('not run')")
        self.assertIn("Approval blocked", self.check_run(decision, ok=False))

    def release_missing_link_and_missing_test(self):
        self.assertIn("LINK=missing", self.cli("audit"))
        self.assertIn("Missing Decision-Id", self.cli("audit", "--strict", ok=False))
        self.prepare()
        self.approve_and_stage(self.extract())
        self.git("commit", "-m", "Code only review")
        self.assertIn("TEST=unverified", self.cli("audit"))
        self.assertIn("No passing test", self.cli("audit", "--strict", ok=False))

    def release_bad_link_after_hook_bypass(self):
        self.prepare()
        decision = self.extract()
        self.approve_and_stage(decision)
        (self.root / core.FILE).write_text("total = 0\n", encoding="utf-8")
        self.git("add", core.FILE)
        self.git("commit", "--no-verify", "-m", f"Wrong diff\n\nDecision-Id: {decision}")
        self.assertIn("Invalid approval", self.cli("audit", ok=False))

    def release_why_must_match_before_review(self):
        self.prepare()
        decision = self.extract()
        path = self.root / dt.RECORDS / (decision + ".yaml")
        record = json.loads(path.read_text(encoding="utf-8"))
        record["why"]["text"] = "A fabricated reason."
        path.write_text(dt.json_text(record), encoding="utf-8")
        self.assertIn("WorkStart", self.cli("approve", decision, "--reviewer", "local", ok=False))


def suite():
    tests = unittest.TestSuite()
    for cls, prefix in [(core.M1, "test_"), (Boundaries, "boundary_"), (Release, "release_")]:
        tests.addTests(cls(name) for name in dir(cls) if name.startswith(prefix))
    return tests


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(suite())
    sys.exit(not result.wasSuccessful())

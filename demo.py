"""Offline demo. Only the model reply and the reviewer are simulated."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from unittest.mock import patch

import dt


def example(root):
    def run(*args):
        process = subprocess.run(args, cwd=root, encoding="utf-8", capture_output=True,
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if process.returncode:
            raise RuntimeError(process.stderr.strip())
        return process.stdout.strip()

    def cli(*args):
        return run(sys.executable, str(Path(dt.__file__).resolve()), *args)

    print("OFFLINE  |  fixed model response + simulated review  |  temporary Git repo")
    run("git", "init", "-b", "main")
    run("git", "config", "user.name", "Demo")
    run("git", "config", "user.email", "demo@example.invalid")
    run("git", "config", "commit.gpgSign", "false")
    invoice = root / "invoice.py"
    invoice.write_text("def total(price):\n    return int(price)\n", encoding="utf-8")
    (root / "test_invoice.py").write_text(
        "import unittest\nfrom invoice import total\n\n"
        "class Invoice(unittest.TestCase):\n"
        "    def test_cents(self):\n        self.assertEqual(total(12.34), 12.34)\n", encoding="utf-8")
    run("git", "add", "invoice.py", "test_invoice.py")
    run("git", "commit", "-m", "Reproduce lost cents")
    cli("init")
    reason = "Keep cents so the total matches the invoice."
    cli("start", "demo", "--by", "user", "--reason", reason)
    invoice.write_text("def total(price):\n    return round(price, 2)\n", encoding="utf-8")
    run("git", "add", "invoice.py")
    cli("finish", "demo")

    def fixture(prompt):
        return {"event_id": prompt["eligible_why_event_ids"][0], "quote": reason,
                "why": reason, "what": "Round the total to two decimal places."}, "offline-fixture"

    # Exercise the real extraction logic without starting any network client.
    output = io.StringIO()
    with patch.object(Path, "cwd", return_value=root), patch.object(dt, "structured_response", fixture), \
            redirect_stdout(output):
        if dt.main(["extract", "demo", "--allow-send"]):
            raise RuntimeError("Offline draft failed.")
    decision = output.getvalue().strip()
    record = json.loads(cli("show", decision))
    print("WHY     ", record["why"]["text"])
    print("WHAT    ", record["what"]["text"])
    print("DRAFT   ", record["id"], record["status"])
    print("CHECK   ", cli("check", decision, "--requirement", "REQ-1",
                          "--test", "test_invoice.Invoice.test_cents"))
    print("REVIEW  ", cli("approve", decision, "--reviewer", "demo-reviewer"))
    run("git", "add", f".decisiontrace/records/{decision}.yaml")
    run("git", "commit", "-m", "Preserve invoice cents")
    print("COMMIT  ", run("git", "log", "-1", "--format=%(trailers:key=Decision-Id)"))
    print(cli("audit", "--strict"))


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="decisiontrace-demo-") as directory:
            example(Path(directory))
    except (OSError, RuntimeError) as error:
        sys.exit(str(error))

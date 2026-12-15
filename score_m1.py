"""Score a real task cohort from independent human reviews."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from dt import DecisionError, RECORD_ID, RECORDS, git


COHORT = {"task_id", "session_id", "evidence_ref", "change_commit", "decision_id"}
CRITERIA = ("why", "what", "citation", "omission", "post_hoc")
REVIEW = {"task_id", "reviewer", "notes", *CRITERIA}


def load_rows(path, required):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not required.issubset(reader.fieldnames or []):
            raise DecisionError(f"{path.name}: missing expected columns.")
        rows = {}
        for row in reader:
            if None in row or any(row[key] is None for key in required):
                raise DecisionError(f"{path.name}: malformed CSV row.")
            task = row["task_id"].strip()
            if not task or task in rows:
                raise DecisionError(f"{path.name}: task_id must be present and unique.")
            rows[task] = {name: row[name].strip() for name in required}
    return rows


def is_linked(root, task):
    change = task["change_commit"]
    decision = task["decision_id"]
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", change) or not RECORD_ID.fullmatch(decision):
        return False
    output = git(root, "show", "-s", "--format=%(trailers:key=Decision-Id,valueonly)", change, check=False)
    if not output or output.decode("utf-8", errors="replace").strip() != decision:
        return False
    saved = git(root, "show", f"{change}:{RECORDS.as_posix()}/{decision}.yaml", check=False)
    record = json.loads(saved) if saved else {}
    return (record.get("id") == decision and record.get("status") == "approved"
            and record.get("session") == task["session_id"])


def score(root, cohort, reviews):
    sessions = {task["session_id"] for task in cohort.values()}
    if not sessions or "" in sessions or len(sessions) != len(cohort):
        raise DecisionError("Use a distinct, nonempty actual session ID for each real task.")
    if any(not task["evidence_ref"] for task in cohort.values()):
        raise DecisionError("Every task needs a local evidence reference, including failed attempts.")
    commits = [task["change_commit"] for task in cohort.values() if task["change_commit"]]
    if len(commits) != len(set(commits)):
        raise DecisionError("Use a different change commit for each task.")
    reviewers = set()
    for review in reviews:
        if review.keys() != cohort.keys():
            raise DecisionError("Each reviewer must score every task in the cohort.")
        names = {row["reviewer"] for row in review.values()}
        if len(names) != 1 or "" in names or names & reviewers:
            raise DecisionError("Use a different, consistent human reviewer pseudonym per file.")
        reviewers.update(names)
        for row in review.values():
            if any(row[field] not in {"0", "1"} for field in CRITERIA) or not row["notes"]:
                raise DecisionError("Each score must be 0 or 1 with a short explanation.")

    totals = dict.fromkeys((*CRITERIA, "linked"), 0)
    for task_id, task in cohort.items():
        rows = [review[task_id] for review in reviews]
        has_draft = bool(RECORD_ID.fullmatch(task["decision_id"]))
        totals["why"] += has_draft and all(
            row["why"] == row["citation"] == "1" and row["post_hoc"] == "0" for row in rows
        )
        for field in ("what", "citation"):
            totals[field] += has_draft and all(row[field] == "1" for row in rows)
        totals["omission"] += not has_draft or any(row["omission"] == "1" for row in rows)
        totals["post_hoc"] += any(row["post_hoc"] == "1" for row in rows)
        totals["linked"] += is_linked(root, task)

    count = len(cohort)
    print(f"MODE=HUMAN_REVIEW  TASKS={count}  REVIEWERS={len(reviewers)}")
    for field, numerator in totals.items():
        print(f"{field.upper()}={numerator}/{count} ({numerator / count:.1%})")
    if count < 20 or len(reviewers) < 2:
        print("M1=INSUFFICIENT_EVIDENCE")
        return 2
    if totals["why"] * 5 < count * 4:
        print("M1=NO_GO")
        return 1
    print("M1=GO")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="Git repository used for the pilot")
    parser.add_argument("cohort", type=Path)
    parser.add_argument("reviews", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        return score(args.repo, load_rows(args.cohort, COHORT),
                     [load_rows(path, REVIEW) for path in args.reviews])
    except (DecisionError, OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())

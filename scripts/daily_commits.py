#!/usr/bin/env python3
"""Daily commit gardener: small edits + a variable burst of commits.

Behavior (deterministic from the calendar date):
  - 1–2 rest days each ISO week (no commits)
  - On work days: 3–30 commits, count unique per day
  - Each commit tweaks files under activity/ only (app code stays untouched)

Usage:
  python scripts/daily_commits.py              # normal run (commit + push)
  python scripts/daily_commits.py --dry-run    # print plan, touch nothing
  python scripts/daily_commits.py --force      # ignore rest day
  python scripts/daily_commits.py --no-push    # commit locally only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVITY = ROOT / "activity"
JOURNAL = ACTIVITY / "journal.jsonl"
SCRATCH = ACTIVITY / "scratchpad.py"
STATUS = ACTIVITY / "status.json"

MIN_COMMITS = 3
MAX_COMMITS = 30

# GitHub contribution graph keys off this author email.
AUTHOR_NAME = "bitlovely"
AUTHOR_EMAIL = "194095414+bitlovely@users.noreply.github.com"

COMMIT_VERBS = [
    "Tune",
    "Refresh",
    "Nudge",
    "Polish",
    "Adjust",
    "Update",
    "Tidy",
    "Sync",
    "Touch",
    "Revise",
]

COMMIT_NOUNS = [
    "activity log",
    "scratchpad notes",
    "daily status",
    "garden markers",
    "pulse counters",
    "maintenance crumbs",
    "journal entry",
    "heartbeat file",
]


def seeded_rng(*parts: object) -> random.Random:
    material = "|".join(str(p) for p in parts).encode()
    digest = hashlib.sha256(material).hexdigest()
    return random.Random(int(digest[:16], 16))


def iso_week_key(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def rest_weekdays_for_week(day: date) -> set[int]:
    """Return 1–2 ISO weekdays (1=Mon … 7=Sun) that are rest days this week."""
    rng = seeded_rng("rest", iso_week_key(day))
    count = rng.randint(1, 2)
    return set(rng.sample(range(1, 8), count))


def is_rest_day(day: date) -> bool:
    return day.isoweekday() in rest_weekdays_for_week(day)


def commit_count_for(day: date) -> int:
    rng = seeded_rng("commits", day.isoformat())
    return rng.randint(MIN_COMMITS, MAX_COMMITS)


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=ROOT,
        check=check,
        text=True,
        capture_output=True,
    )


def ensure_activity_dir() -> None:
    ACTIVITY.mkdir(parents=True, exist_ok=True)
    if not JOURNAL.exists():
        JOURNAL.write_text("", encoding="utf-8")
    if not SCRATCH.exists():
        SCRATCH.write_text(
            '"""Bot-owned scratchpad. Safe for the daily gardener to rewrite."""\n'
            "\n"
            "MARKER = 0\n"
            "NOTES = []\n",
            encoding="utf-8",
        )
    if not STATUS.exists():
        STATUS.write_text(
            json.dumps({"version": 1, "runs": 0, "last_run": None}, indent=2) + "\n",
            encoding="utf-8",
        )


def append_journal(day: date, index: int, total: int, note: str) -> None:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "date": day.isoformat(),
        "index": index,
        "total": total,
        "note": note,
    }
    with JOURNAL.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=True) + "\n")


def rewrite_scratch(day: date, index: int, rng: random.Random) -> None:
    marker = rng.randint(1, 10_000)
    notes = [
        f"pulse-{day.isoformat()}-{index}",
        f"seed-{rng.randint(1000, 9999)}",
        f"crumb-{rng.choice(['alpha', 'bravo', 'charlie', 'delta', 'echo'])}",
    ]
    body = (
        '"""Bot-owned scratchpad. Safe for the daily gardener to rewrite."""\n'
        "\n"
        f"MARKER = {marker}\n"
        f"DAY = {day.isoformat()!r}\n"
        f"STEP = {index}\n"
        f"NOTES = {notes!r}\n"
    )
    SCRATCH.write_text(body, encoding="utf-8")


def rewrite_status(day: date, index: int, total: int, resting: bool) -> None:
    payload = {
        "version": 1,
        "date": day.isoformat(),
        "step": index,
        "planned_commits": total,
        "resting": resting,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "runs": index,
    }
    STATUS.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def commit_message(day: date, index: int, total: int, rng: random.Random) -> str:
    verb = rng.choice(COMMIT_VERBS)
    noun = rng.choice(COMMIT_NOUNS)
    return f"{verb} {noun} ({day.isoformat()} {index}/{total})"


def git_commit(message: str) -> None:
    run(["git", "add", "activity/journal.jsonl", "activity/scratchpad.py", "activity/status.json"])
    env = os.environ.copy()
    # Keep empty commits from sneaking in; fail loudly if nothing staged.
    diff = run(["git", "diff", "--cached", "--quiet"], check=False)
    if diff.returncode == 0:
        raise RuntimeError("nothing staged for commit — edit step produced no diff")
    run(
        [
            "git",
            "-c",
            f"user.name={AUTHOR_NAME}",
            "-c",
            f"user.email={AUTHOR_EMAIL}",
            "commit",
            "-m",
            message,
        ]
    )


def git_push() -> None:
    # Prefer the current branch's upstream; fall back to origin HEAD.
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    remote = "origin"
    result = run(["git", "push", remote, f"HEAD:{branch}"], check=False)
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"git push failed with exit {result.returncode}")


def plan_for(day: date) -> dict:
    rests = sorted(rest_weekdays_for_week(day))
    resting = is_rest_day(day)
    return {
        "date": day.isoformat(),
        "iso_week": iso_week_key(day),
        "weekday": day.isoweekday(),
        "rest_weekdays": rests,
        "is_rest_day": resting,
        "commit_count": 0 if resting else commit_count_for(day),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print plan only")
    parser.add_argument("--force", action="store_true", help="run even on a rest day")
    parser.add_argument("--no-push", action="store_true", help="commit but do not push")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="override calendar date (YYYY-MM-DD) for planning",
    )
    args = parser.parse_args()

    day = date.fromisoformat(args.date) if args.date else date.today()
    plan = plan_for(day)

    print(json.dumps(plan, indent=2))

    if plan["is_rest_day"] and not args.force:
        print("Rest day — skipping commits. Use --force to override.")
        return 0

    total = commit_count_for(day)
    if plan["is_rest_day"] and args.force:
        print(f"Forced run on rest day: {total} commits")

    if args.dry_run:
        print(f"Dry run: would create {total} commits and {'skip push' if args.no_push else 'push'}.")
        return 0

    ensure_activity_dir()
    rng = seeded_rng("edits", day.isoformat())

    for index in range(1, total + 1):
        note = f"{rng.choice(COMMIT_VERBS).lower()} step {index}"
        append_journal(day, index, total, note)
        rewrite_scratch(day, index, rng)
        rewrite_status(day, index, total, resting=False)
        message = commit_message(day, index, total, rng)
        git_commit(message)
        print(f"committed {index}/{total}: {message}")

    if args.no_push:
        print("Done (no push).")
        return 0

    git_push()
    print(f"Pushed {total} commits for {day.isoformat()}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

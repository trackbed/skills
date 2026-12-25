#!/usr/bin/env python3
"""Run a pre-registered, blinded ablation of agent instruction text.

Usage:
  ablation.py prereg  --eval-dir DIR [--replace]
  ablation.py build   --eval-dir DIR [--sandbox DIR]
  ablation.py run     --eval-dir DIR [--task ID] [--condition NAME] [--replicate N ...] [--parallel N]
  ablation.py audit   --eval-dir DIR
  ablation.py blind   --eval-dir DIR
  ablation.py probe   --eval-dir DIR
  ablation.py judge   --eval-dir DIR
  ablation.py score   --eval-dir DIR
  ablation.py status  --eval-dir DIR

Run from inside the repository under test. DIR holds plan.json and the files it names; see the
skill's assets/plan.example.json. Every command after `prereg` refuses to continue when the plan,
a file it names, a resolved commit, or the text under test changed since pre-registration.

Exit status: 0 on success, 1 when a command finds a problem it reports, 2 on bad usage.
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ablation_grade as grade  # noqa: E402
import ablation_runs as runs  # noqa: E402
from ablation_budget import Budget  # noqa: E402
from ablation_plan import LOCK_NAME, Plan, PlanError, load_plan, repo_root, verify_lock, write_lock  # noqa: E402


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "command", choices=["prereg", "build", "run", "audit", "blind", "probe", "judge", "score", "status"]
    )
    parser.add_argument("--eval-dir", required=True, type=Path)
    parser.add_argument("--replace", action="store_true", help="prereg: re-register before any run exists")
    parser.add_argument("--sandbox", help="build: directory outside every repository for snapshots and runs")
    parser.add_argument("--task")
    parser.add_argument("--condition")
    parser.add_argument("--replicate", type=int, action="append", help="run: replicate number; repeatable")
    parser.add_argument("--parallel", type=int, default=1)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    try:
        repo = repo_root(Path.cwd())
        plan = load_plan(args.eval_dir)
        budget = Budget(plan)
        exclusive = args.command in {"prereg", "build", "run", "judge"}
        with budget.exclusive_command() if exclusive else nullcontext():
            return execute(args, repo, plan, budget)
    except PlanError as error:
        print(f"ablation: {error}", file=sys.stderr)
        return 1


def execute(args: argparse.Namespace, repo: Path, plan: Plan, budget: Budget) -> int:
    """Run one command and return its exit status; every command but `prereg` first proves the lock still matches."""
    if args.command == "prereg":
        lock = write_lock(plan, repo, args.replace)
        print(
            json.dumps(
                {"lock": str(plan.eval_dir / LOCK_NAME), "plan": lock["plan"], "resolved": lock["resolved"]},
                indent=2,
            )
        )
        return 0
    lock = verify_lock(plan, repo)
    if args.command == "build":
        root = runs.sandbox_root(plan, args.sandbox)
        summary = runs.build(plan, repo, lock, root)
        print(json.dumps({t: {c: s["text_files"] for c, s in conds.items()} for t, conds in summary.items()}, indent=2))
    elif args.command == "run":
        root = runs.sandbox_root(plan, None)
        jobs = runs.schedule(plan, args.task, args.condition, args.replicate)
        snapshots = runs.load_snapshots(plan, lock)
        runs.run_all(plan, budget, root, snapshots, jobs, args.parallel)
    elif args.command == "audit":
        report = runs.audit(plan, repo, runs.load_snapshots(plan, lock))
        invalid = [r for r in report["runs"] if not r["valid"]]
        print(
            json.dumps(
                {"runs": len(report["runs"]), "invalid": invalid, "never_opened": report["never_opened"]}, indent=2
            )
        )
        return 1 if invalid else 0
    elif args.command == "blind":
        grade.require_audit(plan)
        print(json.dumps({"bundles": len(grade.blind(plan, grade.sandbox_dir(plan)))}))
    elif args.command == "probe":
        grade.require_audit(plan)
        grade.run_probes(plan, repo, lock)
    elif args.command == "judge":
        judged = grade.judge(plan, grade.sandbox_dir(plan), budget)
        print(json.dumps(judged))
        return 1 if judged["budget_blocked"] else 0
    elif args.command == "score":
        scorecard = grade.verdict(plan, repo, lock)
        sys.stdout.write(grade.render(plan, scorecard))
        return 1 if scorecard["incomplete"] or scorecard["blocked_paths"] else 0
    elif args.command == "status":
        print(json.dumps({"lock": "verified", **budget.status()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

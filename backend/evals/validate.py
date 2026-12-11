"""Validate scenario files without running the pipeline.

CI and contributors use this before opening a PR:

    cd backend && ../.venv/Scripts/python -m evals.validate
    cd backend && ../.venv/Scripts/python -m evals.validate ../evals/scenarios/my-case.json

Exit code 0 means every file is runnable as a test fixture; 1 means at least one is not,
and the reason is printed for each.
"""

from __future__ import annotations

import sys
from pathlib import Path

from evals.run import DEFAULT_SCENARIOS
from evals.schema import ScenarioError, load_scenario_file


def _targets(argv: list[str]) -> list[Path]:
    if not argv:
        return sorted(Path(DEFAULT_SCENARIOS).glob("*.json"))
    paths: list[Path] = []
    for arg in argv:
        path = Path(arg)
        paths.extend(sorted(path.glob("*.json")) if path.is_dir() else [path])
    return paths


def main(argv: list[str] | None = None) -> int:
    paths = _targets(list(sys.argv[1:] if argv is None else argv))
    if not paths:
        print("no scenario files found", file=sys.stderr)
        return 2

    failures = 0
    for path in paths:
        try:
            scenario = load_scenario_file(path)
        except (ScenarioError, KeyError, TypeError, ValueError) as exc:
            failures += 1
            print(f"FAIL {path.name}: {exc}")
            continue
        print(
            f"ok   {path.name}: {scenario.id} ({scenario.severity}, "
            f"{len(scenario.deploys)} deploys, {len(scenario.logs)} logs, "
            f"{len(scenario.runbooks)} runbooks, {len(scenario.red_herrings)} decoys)"
        )

    print(f"\n{len(paths) - failures}/{len(paths)} scenario file(s) valid")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

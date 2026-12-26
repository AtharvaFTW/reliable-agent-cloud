"""Fail when a planted bug got past our tests. mutmut reports success even then."""

import json
import sys
from pathlib import Path

STATS_FILE = Path("mutants/mutmut-cicd-stats.json")
ESCAPED = ("survived", "no_tests", "suspicious")


def problem(stats: dict[str, int]) -> str | None:
    escaped = sum(stats[kind] for kind in ESCAPED)
    if escaped == 0:
        return None
    return (
        f"{escaped} of {stats['total']} planted bugs got past the tests. See: uv run mutmut results"
    )


if __name__ == "__main__":
    sys.exit(problem(json.loads(STATS_FILE.read_text())))

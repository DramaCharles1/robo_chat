#!/usr/bin/env bash
# Quality gate: enforce coverage thresholds (line >= 90%, branch >= 80%)
# from the coverage.json produced by pytest-cov (see pyproject.toml).
set -euo pipefail

if [[ ! -f coverage.json ]]; then
    echo "FAIL: coverage.json not found - run pytest first" >&2
    exit 1
fi

python3 - <<'PY'
import json
import sys

with open("coverage.json") as f:
    data = json.load(f)
totals = data["totals"]
line = float(totals["percent_covered"])
num_branches = int(totals.get("num_branches", 0))
covered_branches = int(totals.get("covered_branches", 0))
branch = (100.0 * covered_branches / num_branches) if num_branches else 100.0
print(f"line coverage = {line:.1f}% (gate: >= 90.0%)")
print(f"branch coverage = {branch:.1f}% (gate: >= 80.0%)")
if line < 90.0 or branch < 80.0:
    print("FAIL: coverage gates not met")
    sys.exit(1)
print("PASS: coverage gates met")
PY

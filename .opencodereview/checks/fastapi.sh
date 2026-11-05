#!/usr/bin/env bash
# FastAPI stack gate: project guards + static resolution of the installed check globs.
# Rationale: the deterministic half of the fastapi rules (guards, glob resolution against the
# real tree, greppable content invariants) fails here, so a violation fails CI and not only
# review; OCR review keeps the prose half of each check.
set -euo pipefail

gate_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" && pwd)
repo_root=$(cd -- "$gate_dir/../.." && pwd)
backend="$repo_root/backend"

if [[ ! -e "$backend/.venv" ]]; then
  echo "fastapi.sh: backend/.venv missing; create it (uv venv backend/.venv) before gating" >&2
  exit 1
fi

# shortcut: guards run from backend/, where the project pyproject (and pytest config) live; from
# the repo root pytest resolves another rootdir and config.toml follows cwd.
echo "== guards (backend/) =="
(cd "$backend" && source .venv/bin/activate && ruff check . && ty check . && pytest -q)

echo "== fastapi rule checks (repo root) =="
cd "$repo_root"
python3 "$gate_dir/rules-check.py"

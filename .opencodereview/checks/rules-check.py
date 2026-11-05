"""Resolve the installed fastapi stack against the tree and enforce its greppable invariants.

Gate rationale: the deterministic half of the fastapi rules (glob resolution plus the
content invariants below) fails here, so a violation fails CI and not only review; the
prose half of each check stays with OCR review.

shortcut: reads one installed stack directory (`.opencode/rules/<stack>/checks/NN-slug.md`);
if a second stack gains deterministic checks, add its directory to STACK_CHECK_DIRS.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from pathlib import Path

JUNK_DIRS = frozenset({"__pycache__", "node_modules"})
STACK_CHECK_DIRS = (".opencode/rules/fastapi/checks",)
RULE_PREFIX = "[fastapi-best-practices]"

# Proofs the widened globs from features 034/035 and the streaming seam from 032 really
# match the moved code. A trailing "/" means "at least one match under this directory".
REQUIRED = {
    "01-routes": ("backend/src/presentation/http/api/routers/agents.py",),
    "02-streaming": ("backend/src/presentation/http/streaming/vercel.py",),
    "03-schemas": ("backend/src/presentation/http/api/schemas/agents.py",),
    "07-domain-application": ("backend/src/domain/", "backend/src/application/"),
}

# (what, scope glob, pattern, expected line count, allowed glob). Skipped files matching
# the allowed glob are legal exceptions.
CONTENT_CHECKS = (
    ("app instantiated once", "backend/src/**/*.py", r"\bFastAPI\(", 1, ""),
    ("no module-level APIRouter", "backend/src/**/*.py", r"^APIRouter\(", 0, ""),
    ("router factory mounted once", "backend/src/**/*.py", r"include_router\(create_api_router\(\), prefix=.*tags=", 1, ""),
    ("no route decorators on the app object", "backend/src/**/*.py", r"^\s*@app\.", 0, ""),
    ("no HTTPException in the app", "backend/src/**/*.py", "HTTPException", 0, ""),
    ("stream framing owned by the SDK adapter", "backend/src/**/*.py", r"StreamingResponse\(", 0, ""),
    ("no print outside bootstrap", "backend/src/**/*.py", r"\bprint\(", 0, "backend/src/bootstrap.py"),
    ("settings read only in the config layer", "backend/src/**/*.py", r"os\.getenv|os\.environ", 0,
     "backend/src/infrastructure/config/**/*.py"),
    ("agent SDK kept out of domain and application", "backend/src/{domain,application}/**/*.py",
     r"pydantic_ai", 0, ""),
)
# Deliberately NOT enforced repo-wide (the installed rules allow the code, so enforcing them
# would fail the tree): "exactly one `from fastapi import FastAPI`" — app.py and bootstrap.py
# both import it legitimately — and repo-wide bans on `@app.get`/`HTTPException`, which the
# error-handler test's own probe app uses. The scoped backend/src invariants above still ban both.

SCAFFOLD_AREAS = ("backend/src", "backend/tests")


def is_junk(path: str) -> bool:
    return any(part.startswith(".") or part in JUNK_DIRS or part.endswith(".egg-info") for part in path.split("/"))


def expand_braces(pattern: str) -> list[str]:
    start = pattern.find("{")
    if start < 0:
        return [pattern]
    depth = 0
    end = -1
    for index in range(start, len(pattern)):
        if pattern[index] == "{":
            depth += 1
        elif pattern[index] == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end < 0:
        return [pattern]
    parts: list[str] = []
    depth = 0
    current = ""
    for char in pattern[start + 1 : end]:
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return [expanded for part in parts for expanded in expand_braces(pattern[:start] + part + pattern[end + 1 :])]


def read_checks(root: Path) -> list[tuple[str, list[str]]]:
    checks: list[tuple[str, list[str]]] = []
    for relative in STACK_CHECK_DIRS:
        directory = root / relative
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.md")):
            globs: list[str] = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("globs:"):
                    globs = json.loads(line[len("globs:") :].strip())
            checks.append((path.name.removesuffix(".md"), globs))
    return checks


def resolve(globs: list[str], root: Path) -> list[str]:
    found: set[str] = set()
    for pattern in globs:
        for expanded in expand_braces(pattern):
            found.update(m for m in glob.glob(expanded, recursive=True, root_dir=str(root)) if not is_junk(m))
    return sorted(found)


def files_for(scope: str, root: Path, allowed: str) -> list[str]:
    allowed_set = {
        expand for pattern in expand_braces(allowed) for expand in glob.glob(pattern, recursive=True, root_dir=str(root))
    }
    return sorted(
        m
        for pattern in expand_braces(scope)
        for m in glob.glob(pattern, recursive=True, root_dir=str(root))
        if not is_junk(m) and m not in allowed_set
    )


def source_lines(path: Path) -> list[str]:
    with open(path, encoding="utf-8", errors="ignore") as handle:
        return handle.read().splitlines()


def scaffolded(root: Path) -> list[str]:
    dead: list[str] = []
    for area in SCAFFOLD_AREAS:
        live: set[Path] = set()
        for current, subdirs, files in os.walk(root / area, topdown=False):
            path = Path(current)
            if path.name in JUNK_DIRS:
                continue
            children = [Path(current) / name for name in subdirs if name not in JUNK_DIRS]
            if any(not name.endswith(".pyc") for name in files) or any(child in live for child in children):
                live.add(path)
            else:
                dead.append(str(path.relative_to(root)))
    return sorted(dead)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="tree to check (default: the repo root above this script)")
    root = (parser.parse_args().root or Path(sys.argv[0]).resolve().parents[2])
    problems: list[str] = []

    checks = read_checks(root)
    matches_by_name = {name: resolve(globs, root) for name, globs in checks}
    if not checks:
        problems.append(f"NO STACK CHECKS in {' '.join(STACK_CHECK_DIRS)}")
    print(f"stack checks (root={root}):")
    resolved = 0
    for name, globs in checks:
        matches = matches_by_name[name]
        if not matches:
            problems.append(f"UNRESOLVED {name}: globs={' '.join(globs)}")
            continue
        resolved += 1
        print(f"  {name:<22} globs={' '.join(globs)} files={len(matches):>3}: {' '.join(matches[:4])}")
    print(f"resolved {resolved}/{len(checks)}")

    for name, needles in REQUIRED.items():
        matches = matches_by_name.get(name, [])
        for needle in needles:
            hit = needle in matches or any(m.startswith(needle) for m in matches)
            if not hit:
                problems.append(f"MISSING PROOF {name}: {needle}")
            else:
                print(f"proof {name} <- {needle}")

    if checks:
        gate_file = root / ".opencodereview/rule.json"
        if not gate_file.is_file():
            problems.append("NO GATES installed: .opencodereview/rule.json missing")
        else:
            installed = [
                rule["path"]
                for rule in json.loads(gate_file.read_text(encoding="utf-8"))["rules"]
                if rule["rule"].startswith(RULE_PREFIX)
            ]
            expected = [globs[0] if len(globs) == 1 else "{" + ",".join(globs) + "}" for _, globs in checks]
            if len(installed) != len(expected):
                problems.append(f"DRIFT stack count: installed={len(installed)} md={len(expected)}")
            drifted = [
                f"DRIFT {name}: installed={got!r} md={want!r}"
                for (name, _), got, want in zip(checks, installed, expected, strict=False)
                if got != want
            ]
            problems.extend(drifted)
            if not drifted and len(installed) == len(expected):
                print(f"gates match md globs ({len(expected)})")

    for what, scope, pattern, expected_count, allowed in CONTENT_CHECKS:
        scope_files = files_for(scope, root, allowed)
        expression = re.compile(pattern)
        offenders = [
            f"{path}:{number}"
            for path in scope_files
            for number, line in enumerate(source_lines(root / path), 1)
            if expression.search(line)
        ]
        if len(offenders) != expected_count:
            problems.append(
                f"INVARIANT {what}: {len(offenders)} hits (expected {expected_count}) in {len(scope_files)} files"
            )
        else:
            print(f"invariant {what}: {len(offenders)} hits in {len(scope_files)} files")

    dead = scaffolded(root)
    if dead:
        problems.append(f"SCAFFOLDING empty dirs: {' '.join(dead)}")
    else:
        print(f"no scaffolding under {' '.join(SCAFFOLD_AREAS)}")

    for problem in problems:
        print(f"FAIL {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

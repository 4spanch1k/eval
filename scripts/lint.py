"""Small dependency-policy lint for the standard-library-only Milestone 0."""

from __future__ import annotations

import ast
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIRECTORIES = (ROOT / "src", ROOT / "tests", ROOT / "scripts")
FORBIDDEN_IMPORTS = {
    "celery",
    "fastapi",
    "pydantic",
    "redis",
    "sqlalchemy",
}


def imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def main() -> int:
    errors: list[str] = []
    for directory in PYTHON_DIRECTORIES:
        for path in directory.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except SyntaxError as error:
                errors.append(f"{path.relative_to(ROOT)}:{error.lineno}: {error.msg}")
                continue
            forbidden = imported_roots(tree) & FORBIDDEN_IMPORTS
            if forbidden:
                names = ", ".join(sorted(forbidden))
                errors.append(f"{path.relative_to(ROOT)} imports forbidden runtime dependency: {names}")

    if errors:
        print("Lint failed:", *errors, sep="\n- ")
        return 1

    print("Lint passed: no forbidden runtime dependencies or syntax errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

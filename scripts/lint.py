"""Small syntax and dependency-boundary lint for the Python packages."""

from __future__ import annotations

import ast
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON_DIRECTORIES = (ROOT / "src", ROOT / "tests", ROOT / "scripts")
CORE_FORBIDDEN_IMPORTS = {
    "celery",
    "fastapi",
    "pydantic",
    "redis",
    "sqlalchemy",
}
INGESTION_FORBIDDEN_NETWORK_IMPORTS = {
    "httpx",
    "requests",
    "socket",
    "urllib",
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
            relative = path.relative_to(ROOT)
            is_api_code = relative.parts[:2] == ("src", "eval_api")
            is_api_test = relative.parts[:2] == ("tests", "api")
            is_core_code = relative.parts[:2] == ("src", "eval_core")
            is_ingestion_code = relative.parts[:2] == ("src", "eval_ingestion")
            imported = imported_roots(tree)
            forbidden = (
                set()
                if is_api_code or is_api_test
                else imported & CORE_FORBIDDEN_IMPORTS
            )
            if is_core_code and "eval_ingestion" in imported:
                forbidden.add("eval_ingestion")
            if is_core_code and "eval_api" in imported:
                forbidden.add("eval_api")
            if is_ingestion_code and "eval_api" in imported:
                forbidden.add("eval_api")
            if is_ingestion_code:
                forbidden.update(imported & INGESTION_FORBIDDEN_NETWORK_IMPORTS)
            if forbidden:
                names = ", ".join(sorted(forbidden))
                errors.append(f"{path.relative_to(ROOT)} imports forbidden runtime dependency: {names}")

    if errors:
        print("Lint failed:", *errors, sep="\n- ")
        return 1

    print("Lint passed: dependency boundaries and Python syntax are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

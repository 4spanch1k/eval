from __future__ import annotations

import argparse
from collections.abc import Sequence

from eval_core import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eval",
        description="Eval headless core CLI",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("info", help="show the current milestone and version")
    subparsers.add_parser("run", help="reserved for a future conversation runner")
    subparsers.add_parser("regression", help="reserved for future run comparison")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "info":
        print(f"Eval Core {__version__}")
        print("Milestone 0: domain contracts and CLI skeleton")
        return 0

    if args.command in {"run", "regression"}:
        print(f"'{args.command}' is not implemented in Milestone 0.")
        return 2

    build_parser().print_help()
    return 0

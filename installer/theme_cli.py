"""Command-line interface for community themes (used by ``jinn theme``)."""

from __future__ import annotations

import argparse
from typing import Sequence

from .themes import (
    ThemeError,
    enable_theme,
    install_from_source,
    list_themes,
    parse_manifest,
)


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch theme subcommands without invoking a shell."""
    parser = argparse.ArgumentParser(prog="jinn theme", description="Jinn OS themes")
    sub = parser.add_subparsers(dest="action")

    install = sub.add_parser("install", help="Install a theme from a URL, GitHub repo, or path")
    install.add_argument("source")
    install.add_argument("--dry-run", action="store_true")

    listing = sub.add_parser("list", help="List installed themes")
    enable = sub.add_parser(
        "enable",
        aliases=["apply", "set"],
        help="Select an installed theme",
    )
    enable.add_argument("name")
    validate = sub.add_parser("validate", help="Validate a local theme directory")
    validate.add_argument("path")

    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.action == "install":
            manifest = install_from_source(args.source, dry_run=args.dry_run)
            verb = "Would install" if args.dry_run else "Installed"
            print(f"{verb} theme '{manifest.name}': {manifest.description}")
        elif args.action == "list":
            themes = list_themes()
            if not themes:
                print("No community themes installed.")
            for theme in themes:
                print(f"{theme.name}\t{theme.description}")
        elif args.action in ("enable", "apply", "set"):
            enable_theme(args.name)
            print(f"Selected theme '{args.name}'.")
        elif args.action == "validate":
            from pathlib import Path

            from .themes import _find_manifest

            manifest = parse_manifest(_find_manifest(Path(args.path)))
            print(f"OK: {manifest.name} — {manifest.description}")
        else:
            parser.print_help()
    except ThemeError as exc:
        print(f"jinn theme: {exc}")
        return 1
    return 0

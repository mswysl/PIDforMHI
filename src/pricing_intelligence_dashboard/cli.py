"""CLI entry point: `pid run`."""

from __future__ import annotations

import argparse
import logging
import sys

from . import __version__
from .config import Settings
from .pipeline import run as run_pipeline


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _cmd_run(args: argparse.Namespace) -> int:
    _configure_logging(args.verbose)
    settings = Settings.load()
    report = run_pipeline(settings, dry_run=args.dry_run)
    if report:
        print(f"Report: {report}")
    else:
        print("Pipeline finished with no report (no successful extractions).")
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    _configure_logging(args.verbose)
    settings = Settings.load()
    print(f"Pricing Intelligence Dashboard {__version__}")
    print(f"  model:         {settings.model}")
    print(f"  db:            {settings.db_path}")
    print(f"  reports:       {settings.reports_dir}")
    print(f"  seed:          {settings.seed_path}")
    print(f"  concurrency:   {settings.concurrency}")
    print(f"  api key set:   {bool(settings.anthropic_api_key)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pid",
        description="Pricing Intelligence Dashboard — Nashville home inspection pricing pipeline.",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Execute the weekly pipeline end-to-end.")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="Run fetch + extract + report, but do not persist snapshots.",
    )
    run.set_defaults(func=_cmd_run)

    info = sub.add_parser("info", help="Show resolved configuration.")
    info.set_defaults(func=_cmd_info)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

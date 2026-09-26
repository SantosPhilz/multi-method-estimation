"""Command-line entry point for the estimation report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .core import build_report
from .io import load_estimates, load_weights


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mme",
        description="Combine method estimates by country and segment, with sensitivity and uncertainty.",
    )
    parser.add_argument("estimates", type=Path, help="CSV with country, segment, method, estimate, relative_sd")
    parser.add_argument("--weights", type=Path, required=True, help="JSON object of positive method weights")
    parser.add_argument("--output", type=Path, help="Write JSON to this path (default: standard output)")
    parser.add_argument("--samples", type=int, default=2000, help="Monte Carlo draws; 0 omits uncertainty (default: 2000)")
    parser.add_argument("--seed", type=int, default=42, help="Reproducible Monte Carlo seed (default: 42)")
    parser.add_argument("--shock", type=float, default=0.10, help="Upward one-at-a-time shock as a fraction (default: 0.10)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    if args.samples < 0:
        parser.error("--samples must be zero or greater")
    try:
        rows = load_estimates(args.estimates)
        weights = load_weights(args.weights)
        report = build_report(rows, weights, shock_fraction=args.shock, samples=args.samples, seed=args.seed)
        rendered = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"mme: error: {exc}\n")
    return 0

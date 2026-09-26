"""Strict readers for the small, portable CSV and JSON input formats."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .core import EstimateInput, validate_weights


REQUIRED_COLUMNS = {"country", "segment", "method", "estimate", "relative_sd"}


def load_estimates(path: str | Path) -> list[EstimateInput]:
    """Read one estimate per country, segment, and method from a CSV file."""

    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("estimate CSV is empty")
        duplicated = sorted({name for name in reader.fieldnames if reader.fieldnames.count(name) > 1})
        if duplicated:
            raise ValueError(f"estimate CSV has duplicate column(s): {', '.join(duplicated)}")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(f"estimate CSV is missing column(s): {', '.join(sorted(missing))}")
        rows: list[EstimateInput] = []
        for line_number, record in enumerate(reader, start=2):
            if None in record:
                raise ValueError(f"invalid estimate CSV row {line_number}: more values than columns")
            if any(value is None for value in record.values()):
                raise ValueError(f"invalid estimate CSV row {line_number}: fewer values than columns")
            try:
                rows.append(
                    EstimateInput(
                        country=record["country"],
                        segment=record["segment"],
                        method=record["method"],
                        estimate=float(record["estimate"]),
                        relative_sd=float(record["relative_sd"]),
                    )
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid estimate CSV row {line_number}: {exc}") from exc
    if not rows:
        raise ValueError("estimate CSV contains no data rows")
    return rows


def load_weights(path: str | Path) -> dict[str, float]:
    """Read a JSON object mapping method names to positive base weights."""

    def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for method, weight in pairs:
            if method in result:
                raise ValueError(f"weights JSON has duplicate method: {method!r}")
            result[method] = weight
        return result

    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        data = json.load(handle, object_pairs_hook=reject_duplicate_keys)
    if not isinstance(data, dict):
        raise ValueError("weights JSON must be an object mapping methods to weights")
    return validate_weights(data)

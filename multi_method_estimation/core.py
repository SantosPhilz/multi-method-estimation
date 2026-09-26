"""Transparent weighted estimates, sensitivity, and simulation intervals."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
import math
import random
import statistics
from typing import Mapping, Sequence


@dataclass(frozen=True)
class EstimateInput:
    """One method's estimate for a country and segment.

    ``relative_sd`` is the method estimate's standard deviation divided by its
    mean. The simulation treats inputs as independent lognormal variables.
    """

    country: str
    segment: str
    method: str
    estimate: float
    relative_sd: float = 0.0

    def __post_init__(self) -> None:
        for field_name in ("country", "segment", "method"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a nonempty string")
            object.__setattr__(self, field_name, value.strip())
        for field_name in ("estimate", "relative_sd"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{field_name} must be a finite, nonnegative number")
        if self.estimate == 0 and self.relative_sd > 0:
            raise ValueError("relative_sd must be zero when estimate is zero")


@dataclass(frozen=True)
class SegmentEstimate:
    country: str
    segment: str
    estimate: float
    normalized_weights: dict[str, float]
    contributions: dict[str, float]
    missing_methods: tuple[str, ...]


def validate_weights(weights: Mapping[str, float]) -> dict[str, float]:
    """Return a validated copy of positive method weights."""

    if not weights:
        raise ValueError("at least one method weight is required")
    clean: dict[str, float] = {}
    for method, weight in weights.items():
        if not isinstance(method, str) or not method.strip():
            raise ValueError("method weight names must be nonempty strings")
        if method != method.strip():
            raise ValueError(f"method weight name has surrounding whitespace: {method!r}")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight <= 0:
            raise ValueError(f"weight for {method!r} must be a finite, positive number")
        clean[method] = float(weight)
    return clean


def _group_inputs(rows: Sequence[EstimateInput]) -> dict[tuple[str, str], list[EstimateInput]]:
    if not rows:
        raise ValueError("at least one estimate row is required")
    groups: dict[tuple[str, str], list[EstimateInput]] = defaultdict(list)
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        key = (row.country, row.segment, row.method)
        if key in seen:
            raise ValueError(f"duplicate estimate for {key!r}")
        seen.add(key)
        groups[(row.country, row.segment)].append(row)
    return dict(groups)


def _normalized_weights(
    group: Sequence[EstimateInput],
    weights: Mapping[str, float],
    *,
    shocked_method: str | None = None,
    shock_fraction: float = 0.0,
) -> dict[str, float]:
    """Normalize in log space so finite base weights cannot overflow when added."""

    log_shock = math.log1p(shock_fraction) if shocked_method is not None else 0.0
    log_weights = {
        row.method: math.log(weights[row.method]) + (log_shock if row.method == shocked_method else 0.0)
        for row in group
    }
    largest = max(log_weights.values())
    scaled = {method: math.exp(value - largest) for method, value in log_weights.items()}
    denominator = math.fsum(scaled.values())
    return {method: value / denominator for method, value in scaled.items()}


def combine(rows: Sequence[EstimateInput], weights: Mapping[str, float]) -> list[SegmentEstimate]:
    """Weight available methods within each country/segment.

    Base weights do not need to sum to one. When a method is missing from a
    segment, the available methods' weights are renormalized to sum to one.
    """

    clean_weights = validate_weights(weights)
    groups = _group_inputs(rows)
    results: list[SegmentEstimate] = []
    for (country, segment), group in sorted(groups.items()):
        present = {row.method for row in group}
        unknown = present - clean_weights.keys()
        if unknown:
            raise ValueError(f"no weight configured for method(s): {', '.join(sorted(unknown))}")
        normalized = _normalized_weights(group, clean_weights)
        contributions = {row.method: row.estimate * normalized[row.method] for row in group}
        results.append(
            SegmentEstimate(
                country=country,
                segment=segment,
                estimate=math.fsum(contributions.values()),
                normalized_weights=dict(sorted(normalized.items())),
                contributions=dict(sorted(contributions.items())),
                missing_methods=tuple(sorted(clean_weights.keys() - present)),
            )
        )
    return results


def aggregate_countries(segments: Sequence[SegmentEstimate]) -> dict[str, float]:
    """Sum segment estimates within each country."""

    totals: dict[str, float] = defaultdict(float)
    for segment in segments:
        totals[segment.country] += segment.estimate
    return dict(sorted(totals.items()))


def sensitivity(
    rows: Sequence[EstimateInput],
    weights: Mapping[str, float],
    shock_fraction: float = 0.10,
) -> dict[str, dict[str, float]]:
    """One-at-a-time upward shocks to inputs and base method weights.

    An estimate shock increases every input value from one method. A weight
    shock increases that method's base weight, then renormalizes each segment.
    Both shocks leave other inputs unchanged.
    """

    if (
        isinstance(shock_fraction, bool)
        or not isinstance(shock_fraction, (int, float))
        or not math.isfinite(shock_fraction)
        or shock_fraction <= 0
    ):
        raise ValueError("shock_fraction must be a finite, positive number")
    clean_weights = validate_weights(weights)
    baseline = math.fsum(segment.estimate for segment in combine(rows, clean_weights))
    groups = list(_group_inputs(rows).values())
    result: dict[str, dict[str, float]] = {}
    for method in sorted(clean_weights):
        shocked_rows = [
            replace(row, estimate=row.estimate * (1 + shock_fraction))
            if row.method == method
            else row
            for row in rows
        ]
        estimate_total = math.fsum(segment.estimate for segment in combine(shocked_rows, clean_weights))
        shocked_segment_totals = []
        for group in groups:
            normalized = _normalized_weights(
                group,
                clean_weights,
                shocked_method=method,
                shock_fraction=shock_fraction,
            )
            shocked_segment_totals.append(
                math.fsum(row.estimate * normalized[row.method] for row in group)
            )
        weight_total = math.fsum(shocked_segment_totals)
        result[method] = {
            "estimate_shock_total": estimate_total,
            "estimate_shock_delta": estimate_total - baseline,
            "weight_shock_total": weight_total,
            "weight_shock_delta": weight_total - baseline,
        }
    return result


def _quantile(sorted_values: Sequence[float], probability: float) -> float:
    position = (len(sorted_values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * (position - lower)


def _summarize(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "mean": statistics.fmean(values),
        "sd": statistics.pstdev(values),
        "p05": _quantile(ordered, 0.05),
        "p50": _quantile(ordered, 0.50),
        "p95": _quantile(ordered, 0.95),
    }


def simulate_uncertainty(
    rows: Sequence[EstimateInput],
    weights: Mapping[str, float],
    samples: int = 2_000,
    seed: int = 42,
) -> dict[str, object]:
    """Simulate a 90% input-uncertainty interval for each total.

    Each nonzero method input uses an independent lognormal distribution whose
    mean is ``estimate`` and coefficient of variation is ``relative_sd``.
    Base method weights remain fixed across simulations.
    """

    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 1:
        raise ValueError("samples must be a positive integer")
    clean_weights = validate_weights(weights)
    groups = _group_inputs(rows)
    # Validate unknown methods and build normalized weights once.
    combine(rows, clean_weights)
    prepared: list[tuple[str, list[tuple[EstimateInput, float]]]] = []
    for (country, _segment), group in sorted(groups.items()):
        normalized = _normalized_weights(group, clean_weights)
        prepared.append((country, [(row, normalized[row.method]) for row in group]))
    countries = sorted({country for country, _ in groups})
    country_draws = {country: [] for country in countries}
    total_draws: list[float] = []
    generator = random.Random(seed)
    for _ in range(samples):
        totals = {country: 0.0 for country in countries}
        for country, group in prepared:
            for row, normalized_weight in group:
                if row.relative_sd == 0:
                    draw = row.estimate
                else:
                    sigma = math.sqrt(math.log1p(row.relative_sd**2))
                    mu = math.log(row.estimate) - sigma**2 / 2
                    draw = generator.lognormvariate(mu, sigma)
                totals[country] += draw * normalized_weight
        for country in countries:
            country_draws[country].append(totals[country])
        total_draws.append(sum(totals.values()))
    return {
        "samples": samples,
        "seed": seed,
        "countries": {country: _summarize(country_draws[country]) for country in countries},
        "grand_total": _summarize(total_draws),
    }


def build_report(
    rows: Sequence[EstimateInput],
    weights: Mapping[str, float],
    *,
    shock_fraction: float = 0.10,
    samples: int = 2_000,
    seed: int = 42,
) -> dict[str, object]:
    """Produce a JSON-serializable point estimate and diagnostic report."""

    clean_weights = validate_weights(weights)
    segments = combine(rows, clean_weights)
    countries = aggregate_countries(segments)
    report: dict[str, object] = {
        "schema_version": 1,
        "method_weights": dict(sorted(clean_weights.items())),
        "row_count": len(rows),
        "segment_count": len(segments),
        "segments": [
            {
                "country": segment.country,
                "segment": segment.segment,
                "estimate": segment.estimate,
                "normalized_weights": segment.normalized_weights,
                "contributions": segment.contributions,
                "missing_methods": list(segment.missing_methods),
            }
            for segment in segments
        ],
        "country_totals": countries,
        "grand_total": sum(countries.values()),
        "sensitivity": {
            "shock_fraction": shock_fraction,
            "methods": sensitivity(rows, clean_weights, shock_fraction),
        },
    }
    if samples:
        report["uncertainty"] = simulate_uncertainty(rows, clean_weights, samples, seed)
    return report

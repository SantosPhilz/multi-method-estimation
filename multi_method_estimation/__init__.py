"""Multi-Method Estimation Engine public API."""

from .core import (
    EstimateInput,
    SegmentEstimate,
    aggregate_countries,
    build_report,
    combine,
    sensitivity,
    simulate_uncertainty,
    validate_weights,
)
from .io import load_estimates, load_weights

__all__ = [
    "EstimateInput",
    "SegmentEstimate",
    "aggregate_countries",
    "build_report",
    "combine",
    "load_estimates",
    "load_weights",
    "sensitivity",
    "simulate_uncertainty",
    "validate_weights",
]

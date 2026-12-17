# Multi-Method Estimation Engine

A small Python reference implementation for combining several estimates of the same quantity. It makes the weights, missing inputs, contributions, sensitivity, and uncertainty visible in one JSON report. The included countries and numbers are **synthetic**; the project makes no claim about real populations, markets, or financial results.

## What it does

1. Combines method estimates within each country and segment using configurable positive weights.
2. Renormalizes weights when a method is absent from a segment.
3. Sums segments to country totals and country totals to a grand total.
4. Recalculates the grand total after a one-at-a-time increase to each method's estimates and base weight.
5. Simulates input uncertainty with a reproducible seed and reports 5th, 50th, and 95th percentiles.

This is a transparent calculation example, not a forecasting model or an endorsement of any particular weighting scheme. Choose weights and input uncertainty from evidence appropriate to your use case.

## Quick start

Requires Python 3.10 or newer. The engine has no runtime dependencies.

```bash
python -m multi_method_estimation data/synthetic_estimates.csv \
  --weights data/method_weights.json \
  --samples 2000 --seed 42 --shock 0.10 \
  --output report.json
```

From Windows PowerShell, put the command on one line or use PowerShell's backtick for line continuation. To install the `mme` command, run `python -m pip install -e .`, then replace `python -m multi_method_estimation` with `mme`.

Run tests without installing anything:

```bash
python -m unittest discover -s tests -v
```

An example generated from the synthetic inputs is in [`examples/sample_report.json`](examples/sample_report.json).

With the included data, the point estimate is **5,422.79 synthetic units** across three fictional countries. The seeded simulation's central 90% range is approximately **5,087.57 to 5,783.90** units. These numbers only demonstrate the workflow.

## Input format

[`data/synthetic_estimates.csv`](data/synthetic_estimates.csv) illustrates the required columns:

| Column | Meaning |
| --- | --- |
| `country` | Aggregation group. Names are arbitrary strings. |
| `segment` | Additive unit within a country. Every country/segment/method combination must be unique. |
| `method` | Method ID matching a key in the weights JSON. |
| `estimate` | Finite, nonnegative point estimate, in a common unit across all rows. |
| `relative_sd` | Nonnegative coefficient of variation used only by the simulation. For example, `0.12` means an SD of 12% of that method's estimate. It must be zero if `estimate` is zero. |

[`data/method_weights.json`](data/method_weights.json) maps methods to positive base weights:

```json
{"survey": 0.5, "bottom_up": 0.3, "proxy": 0.2}
```

Weights do not need to sum to one. For a segment with only `survey` and `proxy`, their effective weights are `0.5 / (0.5 + 0.2)` and `0.2 / (0.5 + 0.2)`. A missing method contributes nothing; its weight is redistributed proportionally among present methods. Each segment must have at least one configured method.

The readers reject duplicate CSV headers, rows with more or fewer values than the header, and duplicate keys in the weights JSON. Weight normalization is performed in log space so even very large finite base weights do not overflow when combined.

The input rows must represent comparable estimates for the *same* segment quantity. Country segments must be disjoint if their totals are to be summed without double counting.

## Calculation

For available methods $A_s$ in segment $s$, the segment estimate is

$$
\hat{x}_s = \sum_{m \in A_s} \frac{w_m}{\sum_{j \in A_s} w_j} x_{s,m}.
$$

Country totals are the sum of their segment estimates. The JSON report includes each segment's normalized weights, per-method contributions, and missing methods so the calculation can be checked directly.

Sensitivity uses the `--shock` fraction (10% by default):

- **Estimate shock:** multiply one method's estimates in every segment by `1 + shock`, then recalculate the grand total.
- **Weight shock:** multiply one method's base weight by `1 + shock`, then recalculate the grand total with normalized weights.

The reported deltas are differences from the baseline grand total. A positive weight shock can lower the total when that method's values are below the other methods' values. These results show the effect of small changes to the chosen weights; they are not uncertainty bounds.

For uncertainty, each positive input estimate is modeled as an independent lognormal variable with mean equal to `estimate` and coefficient of variation equal to `relative_sd`. Zero relative SD makes an input fixed. Every draw is combined with the same normalized weights and aggregated. The report gives simulation mean, SD, and a central 90% interval (`p05` to `p95`) for each country and the grand total. Use `--samples 0` to omit the simulation.

**Model limitation:** Independence and fixed weights are simplifying assumptions. Shared data sources, correlated methods, uncertain weights, or systematic bias can make these intervals too narrow. The output describes uncertainty under the assumed input model; it is not a statistical confidence interval for the underlying quantity.

## Python API

```python
from multi_method_estimation import build_report, load_estimates, load_weights

rows = load_estimates("data/synthetic_estimates.csv")
weights = load_weights("data/method_weights.json")
report = build_report(rows, weights, samples=2_000, seed=42)
print(report["country_totals"])
```

The core functions (`combine`, `aggregate_countries`, `sensitivity`, and `simulate_uncertainty`) are also available separately. They use only the Python standard library.

## Repository layout

```text
multi_method_estimation/   Calculation, input readers, and CLI
data/                      Synthetic inputs
examples/                  Reproducible JSON report from the synthetic inputs
tests/                     Focused calculation, validation, and CLI tests
.github/workflows/         Standard-library test job
```

## Reproducibility

The sample report is generated with `--samples 2000 --seed 42 --shock 0.10`. A seed reproduces a run in the same Python implementation; exact Monte Carlo draws can vary between Python implementations or versions. Point estimates and sensitivity calculations do not use randomness.

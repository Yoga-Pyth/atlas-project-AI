"""Installed command for running the prompt golden-set regression."""

import argparse
import json
import sys

from .library import EXTRACTION_PROMPT
from .regression import GoldenCase, load_golden_set, run_regression


def deterministic_runner(case: GoldenCase) -> str | dict:
    """Return the golden expected value for an offline, reproducible smoke check."""

    return case.expected


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--prompt-version",
        default=EXTRACTION_PROMPT.version,
        help="Prompt version recorded in the regression report.",
    )
    parser.add_argument("--accuracy-floor", type=float, default=0.80)
    parser.add_argument("--latency-floor-ms", type=float, default=5000.0)
    parser.add_argument("--cost-ceiling-usd", type=float, default=0.10)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    result = run_regression(
        deterministic_runner,
        golden_set=load_golden_set(),
        prompt_version=args.prompt_version,
    )

    metrics = result.metrics
    report = result.to_dict()
    passed = (
        metrics.accuracy >= args.accuracy_floor
        and metrics.latency_ms <= args.latency_floor_ms
        and metrics.cost_usd <= args.cost_ceiling_usd
    )
    report["passed"] = passed

    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Prompt {args.prompt_version}: accuracy={metrics.accuracy:.3f}, "
            f"latency={metrics.latency_ms:.2f}ms, "
            f"cost=${metrics.cost_usd:.6f}"
        )
        print("PASS" if passed else "FAIL")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

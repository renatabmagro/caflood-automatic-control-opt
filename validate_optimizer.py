from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from optimizer.validation import _read_legacy_pickle, validate_run


def _read_result_history(result_file: Path) -> list[dict[str, Any]]:
    value = json.loads(result_file.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("history"), list):
        raise ValueError(f"Result file must contain a history list: {result_file}")
    return [item for item in value["history"] if isinstance(item, dict)]


def _read_docker_evaluations(result_file: Path) -> list[dict[str, float | int | str]]:
    evaluations: list[dict[str, float | int | str]] = []
    seen: set[str] = set()
    for generation_data in _read_result_history(result_file):
        generation = generation_data.get("generation")
        individuals = generation_data.get("individuals")
        if not isinstance(generation, int) or not isinstance(individuals, list):
            continue
        for individual in individuals:
            if not isinstance(individual, dict):
                continue
            required = {"roughness", "global_moran", "lisa_stdev"}
            if not required <= individual.keys():
                continue
            evaluation_dir = str(individual.get("evaluation_dir", ""))
            identity = evaluation_dir or json.dumps(
                [individual[name] for name in sorted(required)],
                sort_keys=True,
            )
            if identity in seen:
                continue
            seen.add(identity)
            evaluations.append(
                {
                    "generation": generation,
                    "roughness": float(individual["roughness"]),
                    "global_moran": float(individual["global_moran"]),
                    "lisa_stdev": float(individual["lisa_stdev"]),
                    "evaluation_dir": evaluation_dir,
                }
            )
    if not evaluations:
        raise ValueError(f"No evaluated individuals found in result history: {result_file}")
    return evaluations


def _summary(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "max": 0.0, "rmse": 0.0}
    return {
        "mean": sum(values) / len(values),
        "max": max(values),
        "rmse": math.sqrt(sum(value * value for value in values) / len(values)),
    }


def _compare_all_evaluations(
    result_file: Path,
    legacy_pickle: Path,
) -> dict[str, Any]:
    docker_rows = _read_docker_evaluations(result_file)
    legacy_rows = _read_legacy_pickle(legacy_pickle)
    matches: list[dict[str, float | int | str]] = []
    roughness_differences: list[float] = []
    moran_differences: list[float] = []
    lisa_differences: list[float] = []
    for docker_row in docker_rows:
        reference = min(
            legacy_rows,
            key=lambda row: abs(row["roughness"] - float(docker_row["roughness"])),
        )
        roughness_difference = float(docker_row["roughness"]) - reference["roughness"]
        moran_difference = (
            float(docker_row["global_moran"]) - reference["global_moran"]
        )
        lisa_difference = float(docker_row["lisa_stdev"]) - reference["lisa_stdev"]
        roughness_differences.append(abs(roughness_difference))
        moran_differences.append(moran_difference)
        lisa_differences.append(lisa_difference)
        matches.append(
            {
                "generation": int(docker_row["generation"]),
                "docker_roughness": float(docker_row["roughness"]),
                "deap_roughness": reference["roughness"],
                "roughness_difference": roughness_difference,
                "global_moran_difference": moran_difference,
                "lisa_stdev_difference": lisa_difference,
                "evaluation_dir": str(docker_row["evaluation_dir"]),
            }
        )
    return {
        "result_file": str(result_file),
        "legacy_pickle": str(legacy_pickle),
        "docker_evaluations": len(docker_rows),
        "deap_evaluations": len(legacy_rows),
        "matches": matches,
        "absolute_difference_summary": {
            "roughness": _summary(roughness_differences),
            "global_moran": _summary([abs(value) for value in moran_differences]),
            "lisa_stdev": _summary([abs(value) for value in lisa_differences]),
        },
        "signed_difference_summary": {
            "global_moran": _summary(moran_differences),
            "lisa_stdev": _summary(lisa_differences),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate an optimized CAFlood run")
    parser.add_argument("--selected-solution", type=Path, required=True)
    parser.add_argument("--report-file", type=Path, required=True)
    parser.add_argument("--reference-csv", type=Path)
    parser.add_argument("--legacy-pickle", type=Path)
    parser.add_argument(
        "--result-file",
        type=Path,
        help="Docker result.json; defaults to result.json beside selected_solution",
    )
    args = parser.parse_args()
    report = validate_run(
        args.selected_solution,
        args.reference_csv,
        args.report_file,
        legacy_pickle=args.legacy_pickle,
    )
    if args.legacy_pickle is not None:
        result_file = args.result_file or args.selected_solution.parent / "result.json"
        report["level_2_all_evaluations"] = _compare_all_evaluations(
            result_file,
            args.legacy_pickle,
        )
        args.report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report["valid"])


if __name__ == "__main__":
    main()

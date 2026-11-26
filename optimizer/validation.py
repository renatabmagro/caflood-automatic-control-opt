from __future__ import annotations

import csv
import json
import pickle
from pathlib import Path
from typing import Any


def validate_run(
    selected_solution: Path,
    reference_csv: Path | None,
    report_file: Path,
    legacy_pickle: Path | None = None,
    expected_roughness_min: float = 0.010,
    expected_roughness_max: float = 0.100,
) -> dict[str, Any]:
    """Validate selected artifacts and optionally compare a DEAP reference table."""
    selected = _read_json(selected_solution)
    required = {"roughness", "global_moran", "lisa_stdev", "evaluation_dir"}
    missing = required - selected.keys()
    if missing:
        raise ValueError(f"Selected solution is missing fields: {sorted(missing)}")
    roughness = float(selected["roughness"])
    if not expected_roughness_min <= roughness <= expected_roughness_max:
        raise ValueError(f"Selected roughness is outside the expected range: {roughness}")
    evaluation_dir = Path(str(selected["evaluation_dir"]))
    if not (evaluation_dir / "evaluation.json").is_file():
        raise FileNotFoundError(f"Missing evaluation manifest: {evaluation_dir}")

    report: dict[str, Any] = {
        "valid": True,
        "selected_solution": selected,
        "reference_comparison": None,
    }
    if reference_csv is not None:
        reference_rows = _read_reference(reference_csv)
        closest = min(
            reference_rows,
            key=lambda row: abs(float(row["roughness"]) - roughness),
        )
        report["reference_comparison"] = {
            "reference_file": str(reference_csv),
            "closest_reference": closest,
            "roughness_difference": abs(
                float(closest["roughness"]) - roughness
            ),
        }
    if legacy_pickle is not None:
        legacy_rows = _read_legacy_pickle(legacy_pickle)
        closest = min(
            legacy_rows,
            key=lambda row: abs(row["roughness"] - roughness),
        )
        report["legacy_deap_comparison"] = {
            "pickle": str(legacy_pickle),
            "closest_reference": closest,
            "roughness_difference": abs(closest["roughness"] - roughness),
            "global_moran_difference": float(selected["global_moran"]) - closest["global_moran"],
            "lisa_stdev_difference": float(selected["lisa_stdev"]) - closest["lisa_stdev"],
        }
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return value


def _read_reference(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows or "roughness" not in rows[0]:
        raise ValueError(f"Reference CSV must contain a roughness column: {path}")
    return rows


def _read_legacy_pickle(path: Path) -> list[dict[str, float]]:
    """Read the first evaluated-individual dictionary from the DEAP notebook."""
    with path.open("rb") as file:
        value = pickle.load(file)
    if not isinstance(value, list) or not value or not isinstance(value[0], dict):
        raise ValueError(f"Unsupported legacy DEAP pickle structure: {path}")
    rows = []
    for roughness, metrics in value[0].items():
        if not isinstance(metrics, (tuple, list)) or len(metrics) < 2:
            continue
        rows.append(
            {
                "roughness": float(roughness),
                "global_moran": float(metrics[0]),
                "lisa_stdev": float(metrics[1]),
            }
        )
    if not rows:
        raise ValueError(f"No evaluated individuals found in legacy pickle: {path}")
    return rows

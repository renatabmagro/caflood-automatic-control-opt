from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rasterio


def process_selected_solution(
    result_file: Path,
    event: str,
    dem: str,
    output_root: Path | None = None,
) -> Path:
    """Create downstream artifacts from the selected optimization output."""
    result = _read_json(result_file)
    selected = result.get("selected")
    if not isinstance(selected, dict):
        raise ValueError(f"{result_file} does not contain a selected solution")

    evaluation_dir = Path(str(selected.get("evaluation_dir", "")))
    if not evaluation_dir.is_dir():
        raise FileNotFoundError(
            f"Selected evaluation directory does not exist: {evaluation_dir}"
        )
    raster = next(
        (
            path
            for path in (evaluation_dir / "output").rglob("*.asc")
            if path.name == "WDraster_PEAK.asc"
            or path.name.endswith("_WDraster_PEAK.asc")
        ),
        None,
    )
    if raster is None:
        raise FileNotFoundError(f"No selected depth raster found under {evaluation_dir}")

    scenario_dir = (output_root or result_file.parent) / _safe_name(event) / _safe_name(dem)
    scenario_dir.mkdir(parents=True, exist_ok=False)
    selected_output = scenario_dir / "selected_output"
    selected_input = scenario_dir / "selected_input"
    shutil.copytree(evaluation_dir / "input", selected_input)
    shutil.copytree(evaluation_dir / "output", selected_output)

    with rasterio.open(raster) as source:
        values = source.read(1)
        nodata = source.nodata
        profile = {
            "width": source.width,
            "height": source.height,
            "crs": str(source.crs) if source.crs else None,
            "transform": tuple(source.transform),
            "nodata": nodata,
        }

    figure, axis = plt.subplots(figsize=(8, 6))
    image = axis.imshow(values, cmap="Blues")
    axis.set_title(f"Selected CAFlood depth - {event} / {dem}")
    axis.set_axis_off()
    figure.colorbar(image, ax=axis, label="Depth")
    figure.tight_layout()
    figure.savefig(scenario_dir / "selected_depth_map.png", dpi=150)
    plt.close(figure)

    table_path = scenario_dir / "selected_metrics.csv"
    with table_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["event", "dem", "roughness", "global_moran", "lisa_stdev"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "event": event,
                "dem": dem,
                "roughness": selected["roughness"],
                "global_moran": selected["global_moran"],
                "lisa_stdev": selected["lisa_stdev"],
            }
        )

    report = {
        "event": event,
        "dem": dem,
        "selected_solution": selected,
        "raster": str(raster),
        "raster_profile": profile,
        "selected_output": str(selected_output),
        "selected_input": str(selected_input),
    }
    (scenario_dir / "selected_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    return scenario_dir


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read result file {path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"Result file must contain a JSON object: {path}")
    return value


def _safe_name(value: str) -> str:
    name = value.strip().replace("/", "_").replace("\\", "_")
    if not name or name in {".", ".."}:
        raise ValueError(f"Invalid scenario name: {value!r}")
    return name

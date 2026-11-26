from __future__ import annotations

import subprocess
import shutil
import json
from pathlib import Path

from .config import write_parameter
from .metrics import Metrics, evaluate_raster


class CafloodRunner:
    """Run exactly one CAFlood candidate in an isolated output directory."""

    def __init__(
        self,
        caflood: Path,
        input_dir: Path,
        input_file: Path,
        output_dir: Path,
        raster_name: str = "WDraster_PEAK.asc",
        timeout: int = 3600,
    ) -> None:
        self.caflood = caflood
        self.input_dir = input_dir
        self.input_file = input_file
        self.output_dir = output_dir
        self.raster_name = raster_name
        self.timeout = timeout

    def prepare(self) -> None:
        """Create a clean run directory and reject stale evaluation artifacts."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if any(self.output_dir.iterdir()):
            raise FileExistsError(
                f"Output directory is not empty: {self.output_dir}. "
                "Choose a new directory to prevent reusing previous results."
            )

    def evaluate(self, roughness: float, generation: int, individual: int) -> Metrics:
        candidate_dir = (
            self.output_dir
            / f"generation_{generation:04d}"
            / f"individual_{individual:04d}_{roughness:.6f}"
        )
        candidate_dir.mkdir(parents=True, exist_ok=False)
        candidate_input_dir = candidate_dir / "input"
        candidate_output_dir = candidate_dir / "output"
        shutil.copytree(self.input_dir, candidate_input_dir)
        candidate_input = candidate_input_dir / self.input_file.name
        simulation_name = candidate_dir.name
        candidate_output_dir.mkdir()
        write_parameter(
            self.input_file,
            candidate_input,
            {
                "Roughness Global": roughness,
                "Simulation Name": simulation_name,
                "Short Name (for outputs)": simulation_name,
            },
        )

        result = subprocess.run(
            [
                str(self.caflood),
                "-WCA2D",
                f"{candidate_input_dir}/",
                candidate_input.name,
                f"{candidate_output_dir}/",
            ],
            cwd=candidate_dir,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            check=False,
        )
        (candidate_dir / "caflood.stdout.log").write_text(
            result.stdout,
            encoding="utf-8",
        )
        (candidate_dir / "caflood.stderr.log").write_text(
            result.stderr,
            encoding="utf-8",
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"CAFlood failed for roughness={roughness}: "
                f"{result.stderr[-1000:]}"
            )

        raster = next(
            (
                path
                for path in candidate_output_dir.rglob("*.asc")
                if path.name == self.raster_name
                or path.name.endswith(f"_{self.raster_name}")
            ),
            None,
        )
        if raster is None:
            raise FileNotFoundError(
                f"CAFlood produced no {self.raster_name} in {candidate_dir}"
            )
        metrics = evaluate_raster(raster)
        metrics = Metrics(
            global_moran=metrics.global_moran,
            lisa_stdev=metrics.lisa_stdev,
            evaluation_dir=candidate_dir,
        )
        manifest = {
            "generation": generation,
            "individual": individual,
            "roughness": roughness,
            "raster": str(raster.relative_to(candidate_dir)),
            **metrics.as_dict(),
        }
        (candidate_dir / "evaluation.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )
        return metrics

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ParameterRange:
    name: str
    values: tuple[float, ...]
    mode: str = "discrete"


@dataclass(frozen=True)
class OptimizationConfig:
    parameter: ParameterRange
    population_size: int
    generations: int
    seed: int
    event: str
    dem: str
    input_dir: Path
    input_file: Path
    output_dir: Path
    result_file: Path
    crossover_probability: float = 0.30
    mutation_probability: float = 0.05
    mutation_sigma: float = 0.02
    mutation_sigma_decrease: float = 0.01
    mutation_sigma_schedule: int = 40
    diversity_until_generation: int = 30
    rounding_decimals: int = 3
    cache_evaluations: bool = True


def read_optimization_config(path: Path) -> OptimizationConfig:
    """Read the complete, reproducible optimization configuration from YAML."""
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"Unable to read optimization config {path}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError(f"Optimization config must be a YAML mapping: {path}")

    optimization = _mapping(document, "optimization")
    parameter_data = _mapping(optimization, "parameter")
    values = tuple(float(value) for value in parameter_data.get("values", ()))
    mode = str(parameter_data.get("mode", "discrete"))
    if mode not in {"discrete", "continuous"}:
        raise ValueError("optimization.parameter.mode must be 'discrete' or 'continuous'")
    if not values or any(value <= 0 for value in values):
        raise ValueError("optimization.parameter.values must contain positive numbers")
    if mode == "continuous" and len(values) != 2:
        raise ValueError("continuous mode requires exactly [min, max]")
    population_size = int(optimization.get("population_size", 12))
    generations = int(optimization.get("generations", 10))
    if population_size < 4 or population_size % 4:
        raise ValueError("population_size must be a multiple of 4 >= 4")
    if generations < 0:
        raise ValueError("generations must be non-negative")
    crossover_probability = float(optimization.get("crossover_probability", 0.30))
    mutation_probability = float(optimization.get("mutation_probability", 0.05))
    mutation_sigma = float(optimization.get("mutation_sigma", 0.02))
    mutation_sigma_decrease = float(
        optimization.get("mutation_sigma_decrease", 0.01)
    )
    mutation_sigma_schedule = int(
        optimization.get("mutation_sigma_schedule", 40)
    )
    diversity_until_generation = int(
        optimization.get("diversity_until_generation", 30)
    )
    rounding_decimals = int(optimization.get("rounding_decimals", 3))
    cache_evaluations = bool(optimization.get("cache_evaluations", True))
    if not 0.0 <= crossover_probability <= 1.0:
        raise ValueError("crossover_probability must be between 0 and 1")
    if not 0.0 <= mutation_probability <= 1.0:
        raise ValueError("mutation_probability must be between 0 and 1")
    if mutation_sigma < 0 or mutation_sigma_decrease < 0:
        raise ValueError("mutation sigma values must be non-negative")
    if mutation_sigma_schedule <= 0:
        raise ValueError("mutation_sigma_schedule must be positive")
    if diversity_until_generation < 0:
        raise ValueError("diversity_until_generation must be non-negative")
    if rounding_decimals < 0:
        raise ValueError("rounding_decimals must be non-negative")

    scenario = _mapping(document, "scenario")
    base_dir = path.parent
    input_dir = _resolve_path(base_dir, str(scenario["input_dir"]))
    input_file = input_dir / str(scenario["input_file"])
    output_dir = _resolve_path(base_dir, str(scenario["output_dir"]))
    result_file = _resolve_path(base_dir, str(scenario["result_file"]))
    if not input_dir.is_dir():
        raise FileNotFoundError(f"Scenario input directory does not exist: {input_dir}")
    if not input_file.is_file():
        raise FileNotFoundError(f"Scenario input file does not exist: {input_file}")
    return OptimizationConfig(
        parameter=ParameterRange(
            name=str(parameter_data.get("name", "Roughness Global")),
            values=values,
            mode=mode,
        ),
        population_size=population_size,
        generations=generations,
        seed=int(optimization.get("seed", 42)),
        crossover_probability=crossover_probability,
        mutation_probability=mutation_probability,
        mutation_sigma=mutation_sigma,
        mutation_sigma_decrease=mutation_sigma_decrease,
        mutation_sigma_schedule=mutation_sigma_schedule,
        diversity_until_generation=diversity_until_generation,
        rounding_decimals=rounding_decimals,
        cache_evaluations=cache_evaluations,
        event=str(scenario["event"]),
        dem=str(scenario["dem"]),
        input_dir=input_dir,
        input_file=input_file,
        output_dir=output_dir,
        result_file=result_file,
    )


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"Missing YAML mapping: {key}")
    return value


def _resolve_path(base_dir: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base_dir / path).resolve()


def write_parameter(
    template: Path,
    destination: Path,
    values: dict[str, str | float],
) -> None:
    """Copy a CAFlood input while replacing only the requested parameters."""
    lines = template.read_text(encoding="utf-8").splitlines()
    replaced: set[str] = set()
    output_lines: list[str] = []
    for line in lines:
        key = line.split(",", 1)[0].strip()
        if key in values:
            output_lines.append(f"{key}, {values[key]}")
            replaced.add(key)
        else:
            output_lines.append(line)

    missing = set(values) - replaced
    if missing:
        raise ValueError(f"Parameters not found in {template}: {sorted(missing)}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(output_lines) + "\n", encoding="utf-8")

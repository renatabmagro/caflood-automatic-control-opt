from __future__ import annotations

import argparse
import shutil
from dataclasses import replace
from pathlib import Path

from .config import read_optimization_config
from .optimize import optimize
from .postprocess import process_selected_solution
from .runner import CafloodRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Optimize CAFlood with NSGA-II")
    parser.add_argument("--caflood", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--population-size", type=int)
    parser.add_argument("--generations", type=int)
    parser.add_argument("--skip-postprocess", action="store_true")
    parser.add_argument("--postprocess-only", action="store_true")
    args = parser.parse_args()
    config = read_optimization_config(args.config)
    if args.population_size is not None or args.generations is not None:
        config = replace(
            config,
            population_size=(
                args.population_size
                if args.population_size is not None
                else config.population_size
            ),
            generations=(
                args.generations
                if args.generations is not None
                else config.generations
            ),
        )
        if config.population_size < 4 or config.population_size % 4:
            raise ValueError("--population-size must be a multiple of 4 >= 4")
        if config.generations < 0:
            raise ValueError("--generations must be non-negative")
    if not args.postprocess_only:
        optimize(
            CafloodRunner(
                caflood=args.caflood,
                input_dir=config.input_dir,
                input_file=config.input_file,
                output_dir=config.output_dir,
            ),
            config=config,
            result_file=config.result_file,
        )
        shutil.copy2(args.config, config.output_dir / "optimizer.yaml")
    if not args.skip_postprocess:
        process_selected_solution(
            config.result_file,
            event=config.event,
            dem=config.dem,
            output_root=config.output_dir,
        )
    print(config.result_file)


if __name__ == "__main__":
    main()

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

from deap import base, creator, tools
import matplotlib.pyplot as plt

from .config import OptimizationConfig
from .runner import CafloodRunner


def optimize(
    runner: CafloodRunner,
    config: OptimizationConfig,
    result_file: Path,
) -> dict[str, object]:
    """Run NSGA-II, maximizing Moran and minimizing LISA standard deviation."""
    population_size = config.population_size
    generations = config.generations
    seed = config.seed
    values = config.parameter.values
    low, high = min(values), max(values)
    random.seed(seed)
    runner.prepare()

    fitness_name = "CafloodFitness"
    individual_name = "CafloodIndividual"
    if not hasattr(creator, fitness_name):
        creator.create(fitness_name, base.Fitness, weights=(1.0, -1.0))
    if not hasattr(creator, individual_name):
        creator.create(individual_name, list, fitness=getattr(creator, fitness_name))

    toolbox = base.Toolbox()
    if config.parameter.mode == "discrete":
        toolbox.register("roughness", random.choice, values)
    else:
        toolbox.register(
            "roughness",
            lambda: round(random.uniform(low, high), config.rounding_decimals),
        )
    toolbox.register(
        "individual",
        tools.initRepeat,
        getattr(creator, individual_name),
        toolbox.roughness,
        1,
    )
    toolbox.register("population", tools.initRepeat, list, toolbox.individual)
    if config.parameter.mode == "discrete":
        toolbox.register("mate", _mate_discrete, values=values)
        toolbox.register("mutate", _mutate_discrete, values=values)
    else:
        toolbox.register("mate", _mate_continuous, decimals=config.rounding_decimals)
        toolbox.register(
            "mutate",
            _mutate_continuous,
            mu=0,
            indpb=1.0,
            decimals=config.rounding_decimals,
        )

    toolbox.register("select", tools.selNSGA2)
    evaluation_cache: dict[float, tuple[float, float, str]] = {}

    def evaluate(individual: list[float], generation: int, index: int) -> tuple[float, float]:
        value = _normalize_value(
            individual[0],
            config.parameter.mode,
            values,
            low,
            high,
            config.rounding_decimals,
        )
        individual[0] = value
        if config.cache_evaluations and value in evaluation_cache:
            global_moran, lisa_stdev, evaluation_dir = evaluation_cache[value]
            setattr(individual, "evaluation_dir", evaluation_dir)
            return global_moran, lisa_stdev
        metrics = runner.evaluate(value, generation, index)
        evaluation_dir = str(metrics.evaluation_dir or "")
        setattr(individual, "evaluation_dir", evaluation_dir)
        if config.cache_evaluations:
            evaluation_cache[value] = (
                metrics.global_moran,
                metrics.lisa_stdev,
                evaluation_dir,
            )
        return metrics.global_moran, metrics.lisa_stdev

    population = toolbox.population(n=population_size)
    for ind in population:
        ind[0] = _normalize_value(
            ind[0],
            config.parameter.mode,
            values,
            low,
            high,
            config.rounding_decimals,
        )
    history: list[dict[str, object]] = []

    for generation in range(generations + 1):
        invalid = [ind for ind in population if not ind.fitness.valid]
        for index, ind in enumerate(invalid):
            ind.fitness.values = evaluate(ind, generation, index)
        population = toolbox.select(population, len(population))
        history.append(
            {
                "generation": generation,
                "individuals": [
                    {
                        "roughness": ind[0],
                        "global_moran": ind.fitness.values[0],
                        "lisa_stdev": ind.fitness.values[1],
                        "evaluation_dir": getattr(ind, "evaluation_dir", ""),
                    }
                    for ind in population
                ],
            }
        )
        if generation == generations:
            break
        parent_count = population_size - 1
        parents = tools.selNSGA2(population, parent_count)
        offspring: list[object] = []
        for pair_index in range(0, len(parents) - 1, 2):
            first = toolbox.clone(parents[pair_index])
            second = toolbox.clone(parents[pair_index + 1])
            if (
                config.parameter.mode == "continuous"
                and random.random() < config.crossover_probability
            ):
                child_first = toolbox.clone(first)
                child_second = toolbox.clone(second)
                toolbox.mate(child_first, child_second)
                child_first[0] = _normalize_value(
                    child_first[0], config.parameter.mode, values, low, high,
                    config.rounding_decimals,
                )
                child_second[0] = _normalize_value(
                    child_second[0], config.parameter.mode, values, low, high,
                    config.rounding_decimals,
                )
                child_first.fitness.values = evaluate(child_first, generation, pair_index)
                child_second.fitness.values = evaluate(
                    child_second, generation, pair_index + 1
                )
                first, second = tools.selNSGA2(
                    [child_first, child_second, first, second],
                    2,
                )
            offspring.extend((first, second))
        if len(parents) % 2:
            offspring.append(toolbox.clone(parents[-1]))

        sigma = _mutation_sigma(config, generation)
        for index, parent in enumerate(offspring):
            if random.random() >= config.mutation_probability:
                continue
            child = toolbox.clone(parent)
            if config.parameter.mode == "continuous":
                toolbox.mutate(child, sigma=sigma)
            else:
                toolbox.mutate(child)
            child[0] = _normalize_value(
                child[0],
                config.parameter.mode,
                values,
                low,
                high,
                config.rounding_decimals,
            )
            child.fitness.values = evaluate(child, generation, index)
            offspring[index] = tools.selNSGA2([parent, child], 1)[0]

        if generation < config.diversity_until_generation:
            random_individual = toolbox.individual()
            random_individual[0] = _normalize_value(
                random_individual[0],
                config.parameter.mode,
                values,
                low,
                high,
                config.rounding_decimals,
            )
            random_individual.fitness.values = evaluate(
                random_individual, generation, len(offspring)
            )
            offspring.append(random_individual)
        population = offspring

    pareto = tools.sortNondominated(population, len(population), first_front_only=True)[0]
    moran_values = [ind.fitness.values[0] for ind in pareto]
    lisa_values = [ind.fitness.values[1] for ind in pareto]
    moran_min, moran_max = min(moran_values), max(moran_values)
    lisa_min, lisa_max = min(lisa_values), max(lisa_values)

    def distance_to_ideal(individual: list[float]) -> float:
        moran_score = (
            1.0
            if moran_max == moran_min
            else (individual.fitness.values[0] - moran_min) / (moran_max - moran_min)
        )
        lisa_score = (
            1.0
            if lisa_max == lisa_min
            else (lisa_max - individual.fitness.values[1]) / (lisa_max - lisa_min)
        )
        return moran_score + lisa_score

    selected = max(pareto, key=distance_to_ideal)
    pareto_front = [
        {
            "roughness": ind[0],
            "global_moran": ind.fitness.values[0],
            "lisa_stdev": ind.fitness.values[1],
            "evaluation_dir": getattr(ind, "evaluation_dir", ""),
        }
        for ind in pareto
    ]
    selected_solution = {
        "roughness": selected[0],
        "global_moran": selected.fitness.values[0],
        "lisa_stdev": selected.fitness.values[1],
        "evaluation_dir": getattr(selected, "evaluation_dir", ""),
        "selection_rule": "maximum sum of normalized Moran and inverse LISA stdev",
        "normalized_score": distance_to_ideal(selected),
    }
    result = {
        "selected": selected_solution,
        "pareto_front": pareto_front,
        "history": history,
        "seed": seed,
        "configuration": {
            "parameter": {
                "name": config.parameter.name,
                "mode": config.parameter.mode,
                "values": list(config.parameter.values),
            },
            "population_size": population_size,
            "generations": generations,
            "genetic_parameters": {
                "crossover_probability": config.crossover_probability,
                "crossover": "random-alpha blend, rounded to configured decimals",
                "mutation_probability": config.mutation_probability,
                "mutation_mu": 0.0,
                "mutation_sigma_initial": config.mutation_sigma,
                "mutation_sigma_decrease": config.mutation_sigma_decrease,
                "mutation_sigma_schedule": config.mutation_sigma_schedule,
                "mutation_indpb": 1.0,
                "elitism": "compare parents and children with NSGA-II",
                "diversity_until_generation": config.diversity_until_generation,
                "rounding_decimals": config.rounding_decimals,
                "cache_evaluations": config.cache_evaluations,
            },
            "event": config.event,
            "dem": config.dem,
            "input_dir": str(config.input_dir),
            "input_file": str(config.input_file),
        },
    }
    result_file.parent.mkdir(parents=True, exist_ok=True)
    result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    (result_file.parent / "selected_solution.json").write_text(
        json.dumps(selected_solution, indent=2),
        encoding="utf-8",
    )
    (result_file.parent / "pareto_front.json").write_text(
        json.dumps(pareto_front, indent=2),
        encoding="utf-8",
    )
    with result_file.with_suffix(".csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["roughness", "global_moran", "lisa_stdev", "evaluation_dir"],
        )
        writer.writeheader()
        writer.writerows(pareto_front)
    _write_plots(result_file.parent, history, pareto_front)
    return result


def _normalize_value(
    value: float,
    mode: str,
    values: tuple[float, ...],
    low: float,
    high: float,
    decimals: int,
) -> float:
    if mode == "discrete":
        return min(values, key=lambda candidate: abs(candidate - value))
    return min(high, max(low, round(value, decimals)))


def _mate_continuous(
    first: list[float],
    second: list[float],
    decimals: int,
) -> tuple[list[float], list[float]]:
    alpha = random.random()
    first_value, second_value = first[0], second[0]
    first[0] = round(
        first_value * alpha + second_value * (1 - alpha),
        decimals,
    )
    second[0] = round(
        first_value * (1 - alpha) + second_value * alpha,
        decimals,
    )
    return first, second


def _mutate_continuous(
    individual: list[float],
    sigma: float,
    mu: float,
    indpb: float,
    decimals: int,
) -> tuple[list[float]]:
    if random.random() < indpb:
        individual[0] = round(
            individual[0] + random.gauss(mu, sigma),
            decimals,
        )
    return (individual,)


def _mutation_sigma(config: OptimizationConfig, generation: int) -> float:
    reduction = (
        config.mutation_sigma_decrease
        * max(generation - 1, 0)
        / config.mutation_sigma_schedule
    )
    return max(0.0, config.mutation_sigma - reduction)


def _mate_discrete(first: list[float], second: list[float], values: tuple[float, ...]):
    if random.random() < 0.5:
        first[0], second[0] = second[0], first[0]
    return first, second


def _mutate_discrete(individual: list[float], values: tuple[float, ...]):
    individual[0] = random.choice(values)
    return (individual,)


def _write_plots(
    output_dir: Path,
    history: list[dict[str, object]],
    pareto_front: list[dict[str, object]],
) -> None:
    """Persist convergence and final Pareto plots for auditability."""
    generations = [int(item["generation"]) for item in history]
    moran_means = [
        sum(float(ind["global_moran"]) for ind in item["individuals"])
        / len(item["individuals"])
        for item in history
    ]
    lisa_means = [
        sum(float(ind["lisa_stdev"]) for ind in item["individuals"])
        / len(item["individuals"])
        for item in history
    ]
    figure, axes = plt.subplots(2, 1, sharex=True)
    axes[0].plot(generations, moran_means, marker="o")
    axes[0].set_ylabel("Global Moran")
    axes[1].plot(generations, lisa_means, marker="o", color="tab:orange")
    axes[1].set_xlabel("Generation")
    axes[1].set_ylabel("LISA stdev")
    figure.tight_layout()
    figure.savefig(output_dir / "objective_evolution.png", dpi=150)
    plt.close(figure)

    figure, axis = plt.subplots()
    axis.scatter(
        [item["lisa_stdev"] for item in pareto_front],
        [item["global_moran"] for item in pareto_front],
    )
    axis.set_xlabel("LISA standard deviation (minimize)")
    axis.set_ylabel("Global Moran (maximize)")
    axis.set_title("Final Pareto front")
    figure.tight_layout()
    figure.savefig(output_dir / "pareto_front.png", dpi=150)
    plt.close(figure)

"""Compare SOC alert-scheduling policies on matched load scenarios."""

import argparse
import math
import random
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.agents.advanced_search_agent import AdvancedSearchAgent
from src.agents.astar_agent import GreedyUrgencyAgent
from src.agents.baseline_agent import BaselineAgent
from src.agents.fifo_agent import FIFOAgent
from src.agents.priority_agent import PriorityAgent
from src.agents.simple_advanced_agent import SimpleAdvancedAgent
from src.config.settings import (
    BASE_ALERTS,
    GLOBAL_SEED,
    LOAD_POINTS,
    NUM_ANALYSTS,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    SIMULATION_HOURS,
)
from src.preprocessing.preprocess_alerts import AlertGenerator
from src.simulator.scheduler import SOCScheduler
from src.utils.metrics import MetricsCalculator


CAPACITY = NUM_ANALYSTS * SIMULATION_HOURS * 60
DATASETS = {
    "Thursday": datetime(2017, 7, 6, 9),
    "Friday": datetime(2017, 7, 7, 9),
}


def make_agents(seed):
    return {
        "Random": BaselineAgent(seed=seed),
        "FIFO": FIFOAgent(),
        "Priority": PriorityAgent(),
        "Greedy urgency": GreedyUrgencyAgent(),
        "Weighted deadline": SimpleAdvancedAgent(),
        "Advanced greedy": AdvancedSearchAgent(),
    }


def load_dataset(path):
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path}. Use python main.py --demo for synthetic data."
        )

    return pd.read_csv(path).to_dict(orient="records")


def select_pool(alerts, seed):
    if not alerts:
        raise ValueError("The alert dataset is empty.")

    rng = random.Random(seed)
    indices = list(range(len(alerts)))
    rng.shuffle(indices)
    chosen = indices[:BASE_ALERTS]
    chosen += rng.choices(indices, k=BASE_ALERTS - len(chosen))

    return [
        {**alerts[index], "alert_id": f"scenario_{position:04d}"}
        for position, index in enumerate(chosen)
    ]


def scale_work(pool, load):
    target = round(load * CAPACITY)
    if not pool or target < len(pool):
        raise ValueError("Requested work is below the one-minute minimum per alert.")

    weights = [float(row["investigation_time"]) for row in pool]
    if any(not math.isfinite(weight) or weight <= 0 for weight in weights):
        raise ValueError("Investigation times must be positive and finite.")

    available = target - len(pool)
    total = sum(weights)
    apportioned = [available * weight / total for weight in weights]
    whole = [math.floor(value) for value in apportioned]

    order = sorted(
        range(len(pool)),
        key=lambda index: apportioned[index] - whole[index],
        reverse=True,
    )

    for index in order[:available - sum(whole)]:
        whole[index] += 1

    return [
        {**row, "investigation_time": minutes + 1}
        for row, minutes in zip(pool, whole)
    ]


def run_dataset(pool, start, seed):
    scheduler = SOCScheduler()
    results = {}

    for load in LOAD_POINTS:
        scenario = scale_work(pool, load)
        results[load] = {}

        for name, agent in make_agents(seed).items():
            scheduler.setup_simulation(scenario, start)
            results[load][name] = {
                **scheduler.run_simulation(agent),
                "requested_load": load,
                "seed": seed,
            }

    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Generate synthetic alerts in memory.")
    parser.add_argument("--data-dir", type=Path, default=PROCESSED_DATA_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--seeds", nargs="+", type=int, default=[GLOBAL_SEED])
    args = parser.parse_args()

    args.results_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    mode = "demo" if args.demo else "csv"

    for seed in dict.fromkeys(args.seeds):
        for index, (day, start) in enumerate(DATASETS.items()):
            dataset_seed = seed + index * 100_000
            slug = day.lower()

            alerts = (
                AlertGenerator(seed=dataset_seed, day=day).generate_base_pool()
                if args.demo
                else load_dataset(args.data_dir / f"alerts_{slug}_synthetic.csv")
            )

            pool = select_pool(alerts, dataset_seed)
            results = run_dataset(pool, start, dataset_seed)
            print(f"\n{day} | mode={mode} | seed={seed}\n")
            print(MetricsCalculator.generate_summary_report(results))

            prefix = args.results_dir / f"{slug}_{mode}_seed{seed}_{stamp}"
            MetricsCalculator.save_results(results, prefix.with_suffix(".json"))
            MetricsCalculator.export_to_csv(results, prefix.with_suffix(".csv"))

    print(f"\nSaved metrics in {args.results_dir}")


if __name__ == "__main__":
    main()
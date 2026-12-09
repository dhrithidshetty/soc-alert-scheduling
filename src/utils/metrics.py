"""Rank SOC scheduling policies and export their metrics."""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd


def load_label(load):
    label = str(load)
    if label.startswith("L=") and label.endswith("x"):
        return float(label[2:-1])
    return float(load)


def display(value):
    return "n/a" if value is None else f"{value:.1f}"


def ranking_key(metrics):
    wait = metrics.get("avg_wait_time")
    return (
        -metrics.get("sla_on_time", 0),
        -metrics.get("completed_alerts", metrics.get("processed_alerts", 0)),
        float("inf") if wait is None else wait,
    )


def ranked_results(results):
    ordered = sorted(
        results.items(),
        key=lambda item: (ranking_key(item[1]), item[0]),
    )

    previous_key = None
    rank = 0

    for position, (name, metrics) in enumerate(ordered, start=1):
        key = ranking_key(metrics)
        if key != previous_key:
            rank = position
            previous_key = key
        yield rank, name, metrics


class MetricsCalculator:
    @staticmethod
    def compare_results(results):
        lines = [
            f"{'Rank':>4}  {'Policy':<22} {'On time':>7} {'Done':>6} "
            f"{'Active':>7} {'Queued':>7} {'Start SLA %':>12} "
            f"{'Eligible':>8} {'Wait min':>9}",
        ]

        for rank, name, row in ranked_results(results):
            completed = row.get("completed_alerts", row.get("processed_alerts", 0))

            lines.append(
                f"{rank:>4}  {name:<22} "
                f"{row.get('sla_on_time', 0):>7} "
                f"{completed:>6} "
                f"{row.get('in_progress_alerts', 0):>7} "
                f"{row.get('queued_alerts', 0):>7} "
                f"{display(row.get('sla_compliance_rate')):>12} "
                f"{row.get('sla_eligible', 0):>8} "
                f"{display(row.get('avg_wait_time')):>9}"
            )

        return "\n".join(lines)

    @staticmethod
    def calculate_improvements(baseline, agent):
        results = {}

        for field, name, lower in [
            ("avg_wait_time", "wait_time_improvement", True),
            ("sla_compliance_rate", "sla_improvement", False),
            ("processed_alerts", "throughput_improvement", False),
        ]:
            base = baseline.get(field)
            score = agent.get(field)

            if base is not None and base > 0 and score is not None:
                change = base - score if lower else score - base
                results[name] = 100 * change / base

        return results

    @staticmethod
    def generate_summary_report(all_load_results):
        blocks = []

        for load, results in sorted(
            all_load_results.items(),
            key=lambda item: load_label(item[0]),
        ):
            blocks.append(
                f"LOAD {load_label(load):.3g}x\n"
                f"{MetricsCalculator.compare_results(results)}"
            )

        return "\n\n".join(blocks)

    @staticmethod
    def save_results(results, filename):
        def serialize(value):
            if isinstance(value, datetime):
                return value.isoformat()
            raise TypeError(f"Unsupported JSON type: {type(value).__name__}")

        with Path(filename).open("w", encoding="utf-8") as stream:
            json.dump(results, stream, indent=2, default=serialize, allow_nan=False)

    @staticmethod
    def export_to_csv(all_load_results, filename):
        records = []

        for load, results in all_load_results.items():
            for agent, metrics in results.items():
                record = {
                    "requested_load": load_label(load),
                    "load_factor": load_label(load),
                    "agent": agent,
                }
                record.update({
                    key: value
                    for key, value in metrics.items()
                    if not isinstance(value, (dict, list))
                })
                records.append(record)

        pd.DataFrame(records).to_csv(filename, index=False)
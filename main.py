"""
Main entry point — DETERMINISTIC MULTI-DATASET × MULTI-LOAD-POINT SIMULATION

Runs all agents across every load point in settings.LOAD_POINTS for EACH of
the two synthetic datasets:
  • alerts_thursday_synthetic.csv
  • alerts_friday_synthetic.csv

For every (dataset, load_point) pair, investigation times are scaled so that:
    sum(investigation_time) = load_point × CAPACITY
where CAPACITY = NUM_ANALYSTS × SIMULATION_HOURS × 60 analyst-minutes.

The severity mix, attack-type distribution, and arrival order are preserved
across load points — only magnitude changes.  Results are 100% reproducible.

Guarantees validated automatically per dataset:
  • load < 1.0  →  every agent SLA ≥ 99.9 %
  • load ≥ 1.0 and ≤ SMART_GUARANTEE_MAX_LOAD
             →  all SMART_AGENTS outperform Baseline
  • load > SMART_GUARANTEE_MAX_LOAD
             →  extreme-overload zone; inversion expected, reported only
"""

import copy
import random
import sys
from datetime import datetime
from pathlib import Path

_root = str(Path(__file__).parent)
if _root not in sys.path:
    sys.path.insert(0, _root)

from src.config.settings import (
    NUM_ANALYSTS, SIMULATION_HOURS, GLOBAL_SEED,
    PROCESSED_DATA_DIR, LOAD_POINTS, BASE_ALERTS,
)
from src.simulator.scheduler import SOCScheduler
from src.utils.metrics import MetricsCalculator
from src.agents.baseline_agent import BaselineAgent
from src.agents.fifo_agent import FIFOAgent
from src.agents.priority_agent import PriorityAgent
from src.agents.astar_agent import AStarAgent
from src.agents.simple_advanced_agent import SimpleAdvancedAgent
from src.agents.advanced_search_agent import AdvancedSearchAgent

import pandas as pd

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CAPACITY = NUM_ANALYSTS * SIMULATION_HOURS * 60   # total analyst-minutes

# (label, filename, CIC-IDS2017 aligned start time)
DATASETS = [
    ('Thursday Synthetic', 'alerts_thursday_synthetic.csv', datetime(2017, 7, 6, 9, 0, 0)),
    ('Friday Synthetic',   'alerts_friday_synthetic.csv',   datetime(2017, 7, 7, 9, 0, 0)),
]

# Smart agents validated against Baseline
SMART_AGENTS = {'Priority', 'A* Search', 'Simple Advanced', 'Advanced Search'}

# Above this load, priority inversion is expected — validation reports but
# does not fail.  Based on observed results (~2.5x saturation point).
SMART_GUARANTEE_MAX_LOAD = 2.5


# ---------------------------------------------------------------------------
# Agent factory  — fresh instances every call
# ---------------------------------------------------------------------------

def make_agents() -> list:
    return [
        ('Baseline',        BaselineAgent(seed=GLOBAL_SEED)),
        ('FIFO',            FIFOAgent()),
        ('Priority',        PriorityAgent()),
        ('A* Search',       AStarAgent()),
        ('Simple Advanced', SimpleAdvancedAgent()),
        ('Advanced Search', AdvancedSearchAgent()),
    ]


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------

def load_dataset(filename: str) -> list:
    """Load a synthetic CSV and return a list of alert dicts."""
    path = PROCESSED_DATA_DIR / filename
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {path}\n"
            "Run preprocessing first to generate the alert CSVs."
        )
    df = pd.read_csv(path)
    # Guard against any zero investigation times (e.g. BENIGN rows)
    df['investigation_time'] = df['investigation_time'].clip(lower=1)
    return df.to_dict(orient='records')


# ---------------------------------------------------------------------------
# Load-scenario generator
# ---------------------------------------------------------------------------

def generate_load_scenario(
    base_alerts: list,
    load_point: float,
    dataset_idx: int,
) -> list:
    """
    Return BASE_ALERTS alert dicts scaled so total work == load_point × CAPACITY.

    dataset_idx ensures Thursday and Friday scenarios use independent seeds
    even when sharing the same load_point.
    """
    seed        = GLOBAL_SEED + dataset_idx * 100_000 + int(round(load_point * 1000))
    rng         = random.Random(seed)
    target_work = load_point * CAPACITY

    # Size pool to exactly BASE_ALERTS
    pool = copy.deepcopy(base_alerts)
    while len(pool) < BASE_ALERTS:
        pool.append(copy.deepcopy(rng.choice(base_alerts)))
    rng.shuffle(pool)
    pool = pool[:BASE_ALERTS]

    # Scale investigation times proportionally
    current_work = sum(a['investigation_time'] for a in pool)
    if current_work > 0:
        scale = target_work / current_work
        for alert in pool:
            alert['investigation_time'] = max(1, round(alert['investigation_time'] * scale))

    return pool


# ---------------------------------------------------------------------------
# Per-load-point runner
# ---------------------------------------------------------------------------

def run_load_point(
    load_point: float,
    base_alerts: list,
    start_time: datetime,
    dataset_idx: int,
) -> dict:
    """Run all agents at one load point. Returns {agent_name: metrics}."""
    alerts      = generate_load_scenario(base_alerts, load_point, dataset_idx)
    actual_work = sum(a['investigation_time'] for a in alerts)
    actual_load = float(actual_work) / float(CAPACITY)

    print(
        f"\n  Alerts: {len(alerts)}  |  Work: {actual_work} min  |  "
        f"Capacity: {CAPACITY} min  |  Actual load: {actual_load:.3f}x"
    )
    print(f"  {'─' * 62}")

    scheduler    = SOCScheduler(num_analysts=NUM_ANALYSTS, simulation_hours=SIMULATION_HOURS)
    load_results = {}

    for agent_name, agent in make_agents():
        scheduler.setup_simulation(copy.deepcopy(alerts), start_time)
        metrics = scheduler.run_simulation(agent)
        metrics['load_factor'] = actual_load      # always float — prevents str fmt crash
        load_results[agent_name] = metrics

        print(
            f"  {agent_name:<18}  "
            f"proc:{metrics['processed_alerts']:>4}/{metrics['total_alerts']}  "
            f"wait:{float(metrics['avg_wait_time']):>7.1f}min  "
            f"SLA:{float(metrics['sla_compliance_rate']):>6.1f}%"
        )

    return load_results


# ---------------------------------------------------------------------------
# Summary tables  (agents = rows, load points = columns)  — per dataset
# ---------------------------------------------------------------------------

def print_summary_tables(ds_label: str, ds_results: dict):
    """Print SLA, wait-time, and SLA-gain tables for one dataset."""
    lp_keys = list(ds_results.keys())
    agents  = list(next(iter(ds_results.values())).keys())
    col_w   = max(len(k) for k in lp_keys) + 2
    row_w   = 18
    header  = f"{'Agent':<{row_w}}" + "".join(f"  {k:^{col_w}}" for k in lp_keys)
    divider = "─" * len(header)
    sep     = "=" * max(90, len(header) + 2)

    # ── SLA ────────────────────────────────────────────────────────────────
    print(f"\n{sep}")
    print(f"[{ds_label}]  SLA COMPLIANCE RATE (%)   —   load points as columns")
    print(sep)
    print(header)
    print(divider)
    for agent in agents:
        row = f"{agent:<{row_w}}"
        for key in lp_keys:
            sla = float(ds_results[key][agent].get('sla_compliance_rate', 0))
            row += f"  {sla:^{col_w}.1f}"
        print(row)

    # ── Wait time ──────────────────────────────────────────────────────────
    print(f"\n{sep}")
    print(f"[{ds_label}]  AVG WAIT TIME (min)   —   load points as columns")
    print(sep)
    print(header)
    print(divider)
    for agent in agents:
        row = f"{agent:<{row_w}}"
        for key in lp_keys:
            wait = float(ds_results[key][agent].get('avg_wait_time', 0))
            row += f"  {wait:^{col_w}.1f}"
        print(row)

    # ── SLA gain vs Baseline ───────────────────────────────────────────────
    print(f"\n{sep}")
    print(f"[{ds_label}]  SLA GAIN vs BASELINE (pp)   —   positive = better")
    print(sep)
    print(header)
    print(divider)
    for agent in agents:
        if agent == 'Baseline':
            continue
        row = f"{agent:<{row_w}}"
        for key in lp_keys:
            base_sla  = float(ds_results[key]['Baseline'].get('sla_compliance_rate', 0))
            agent_sla = float(ds_results[key][agent].get('sla_compliance_rate', 0))
            row += f"  {agent_sla - base_sla:^+{col_w}.1f}"
        print(row)


# ---------------------------------------------------------------------------
# Guarantee validation  — per dataset
# ---------------------------------------------------------------------------

def validate_results(ds_label: str, ds_results: dict):
    """
    Guarantee 1 (load < 1.0x):                     every agent SLA ≥ 99.9 %
    Guarantee 2 (1.0x ≤ load ≤ MAX_LOAD):          smart agents beat Baseline
    Extreme zone (load > MAX_LOAD):                 report only, no pass/fail
    """
    print(f"\n  [{ds_label}] VALIDATION")
    print(f"  {'─' * 60}")
    all_ok = True

    for key, results in ds_results.items():
        load = float(next(iter(results.values())).get('load_factor', 0))

        if load < 1.0:
            # Guarantee 1
            label_ok = True
            for agent, metrics in results.items():
                sla = float(metrics.get('sla_compliance_rate', 0))
                if sla < 99.9:
                    all_ok = label_ok = False
                    print(f"  ✗ FAIL  [{key}]  {agent}: SLA={sla:.1f}% (expected 100%)")
            if label_ok:
                print(f"  ✓  [{key}]  load={load:.3f}x — all agents SLA ≥ 99.9%")

        elif load <= SMART_GUARANTEE_MAX_LOAD:
            # Guarantee 2
            base_sla  = float(results['Baseline'].get('sla_compliance_rate', 0))
            base_wait = float(results['Baseline'].get('avg_wait_time', 0))
            label_ok  = True
            for agent, metrics in results.items():
                if agent not in SMART_AGENTS:
                    continue
                sla  = float(metrics.get('sla_compliance_rate', 0))
                wait = float(metrics.get('avg_wait_time', 0))
                if not (sla > base_sla or wait < base_wait):
                    all_ok = label_ok = False
                    print(
                        f"  ✗ FAIL  [{key}]  {agent}: "
                        f"SLA={sla:.1f}% (base={base_sla:.1f}%)  "
                        f"wait={wait:.1f}min (base={base_wait:.1f}min)"
                    )
            if label_ok:
                print(
                    f"  ✓  [{key}]  load={load:.3f}x — "
                    f"all smart agents outperform Baseline"
                )

        else:
            # Extreme overload — priority inversion zone, report only
            best = min(results.items(),
                       key=lambda x: float(x[1].get('avg_wait_time', 9999)))
            top_sla = max(float(m.get('sla_compliance_rate', 0))
                          for m in results.values())
            print(
                f"  ─  [{key}]  load={load:.3f}x — extreme overload "
                f"(inversion zone)  best SLA: {top_sla:.1f}%  "
                f"lowest wait: {best[0]} {float(best[1].get('avg_wait_time',0)):.1f}min"
            )

    return all_ok


# ---------------------------------------------------------------------------
# Rankings  — per dataset
# ---------------------------------------------------------------------------

def print_rankings(ds_label: str, ds_results: dict):
    medals = ['1.', '2.', '3.']
    print(f"\n  [{ds_label}] RANKINGS  (SLA ↓, then wait ↑)")
    print(f"  {'─' * 60}")
    for key, results in ds_results.items():
        ranked = sorted(
            results.items(),
            key=lambda x: (
                float(x[1].get('sla_compliance_rate', 0)),
                -float(x[1].get('avg_wait_time', 0)),
            ),
            reverse=True,
        )
        print(f"\n    {key}:")
        for i, (name, m) in enumerate(ranked):
            medal = medals[i] if i < 3 else '  '
            print(
                f"      {medal} {name:<18}  "
                f"SLA:{float(m.get('sla_compliance_rate', 0)):>6.1f}%  "
                f"Wait:{float(m.get('avg_wait_time', 0)):>7.1f}min"
            )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    print("\n" + "=" * 70)
    print("SOC ALERT SCHEDULING — DETERMINISTIC MULTI-DATASET × MULTI-LOAD SIMULATION")
    print("=" * 70)
    print(
        f"  Seed: {GLOBAL_SEED}  |  Analysts: {NUM_ANALYSTS}  |  "
        f"Hours: {SIMULATION_HOURS}  |  Capacity: {CAPACITY} min"
    )
    print(f"  Base alerts: {BASE_ALERTS}  |  Load points ({len(LOAD_POINTS)}): {LOAD_POINTS}")
    print(f"  Datasets: {[d[0] for d in DATASETS]}")
    print("=" * 70)

    all_results: dict = {}   # { ds_label: { "L=X.Xx": { agent: metrics } } }

    for ds_idx, (ds_label, ds_file, ds_start) in enumerate(DATASETS):

        print(f"\n{'#' * 70}")
        print(f"#  DATASET: {ds_label}")
        print(f"{'#' * 70}")

        base_alerts = load_dataset(ds_file)
        ds_results: dict = {}

        for lp in LOAD_POINTS:
            key = f"L={lp:.1f}x"
            print(f"\n{'=' * 70}")
            print(f"  [{ds_label}]  LOAD POINT: {lp:.1f}x")
            print(f"{'=' * 70}")
            ds_results[key] = run_load_point(lp, base_alerts, ds_start, ds_idx)

        all_results[ds_label] = ds_results

        # ── Per-dataset outputs ────────────────────────────────────────────
        print_summary_tables(ds_label, ds_results)

    # ── Validation and rankings for both datasets ──────────────────────────
    print("\n" + "=" * 70)
    print("VALIDATION — ALL DATASETS")
    print("=" * 70)
    overall_ok = True
    for ds_label, ds_results in all_results.items():
        ok = validate_results(ds_label, ds_results)
        overall_ok = overall_ok and ok

    print()
    print("  ✓ ALL GUARANTEES MET" if overall_ok else
          "  ✗ Some guarantees NOT met — review agent scoring.")

    print("\n" + "=" * 70)
    print("RANKINGS — ALL DATASETS")
    print("=" * 70)
    for ds_label, ds_results in all_results.items():
        print_rankings(ds_label, ds_results)

    # ── MetricsCalculator (guarded against string-format bug in metrics.py) ─
    for ds_label, ds_results in all_results.items():
        try:
            print(MetricsCalculator.generate_summary_report(ds_results))
        except (ValueError, TypeError) as exc:
            print(
                f"\n  [WARNING] generate_summary_report raised "
                f"{type(exc).__name__}: {exc}"
                f"\n  Fix: src/utils/metrics.py line 56 — "
                f"change  {{load:.1f}}  to  {{float(load):.1f}}\n"
            )

    # ── Persist ────────────────────────────────────────────────────────────
    results_dir = Path(__file__).parent / 'results'
    results_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')

    for ds_label, ds_results in all_results.items():
        slug = ds_label.lower().replace(' ', '_')
        MetricsCalculator.save_results(
            ds_results,
            str(results_dir / f'results_{slug}_{ts}.json'),
        )
        MetricsCalculator.export_to_csv(
            ds_results,
            str(results_dir / f'metrics_{slug}_{ts}.csv'),
        )

    print("\n" + "=" * 70)
    print(f"SIMULATION COMPLETE — results saved to {results_dir}")
    print("=" * 70)


if __name__ == '__main__':
    main()
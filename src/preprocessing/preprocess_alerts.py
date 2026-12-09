"""Create synthetic SOC alert fixtures or preprocess existing alert CSVs."""

import argparse
import copy
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src.config.settings import BASE_DIR, GLOBAL_SEED, NUM_ANALYSTS, SIMULATION_HOURS


REFERENCE_DATES = {
    "Thursday": datetime(2017, 7, 6, 9),
    "Friday": datetime(2017, 7, 7, 9),
}

ATTACK_ATTRS = {
    "APT Campaign": ("Critical", "High", 75),
    "Ransomware": ("Critical", "High", 70),
    "SQL Injection": ("Critical", "High", 14),
    "Bot": ("Critical", "High", 12),
    "DDoS": ("High", "High", 20),
    "XSS": ("High", "High", 19),
    "Brute Force": ("Medium", "Medium", 35),
    "Suspicious": ("Medium", "Medium", 45),
    "PortScan": ("Low", "Low", 52),
    "BENIGN": ("Low", "Low", 5),
    "Web Attack \x96 Brute Force": ("Medium", "Medium", 15),
    "Web Attack \x96 XSS": ("High", "High", 25),
    "Web Attack \x96 Sql Injection": ("Critical", "High", 40),
}

ALERT_SPEC = [
    ("Critical", "APT Campaign", 5),
    ("Critical", "Ransomware", 3),
    ("Critical", "SQL Injection", 12),
    ("Critical", "Bot", 8),
    ("High", "DDoS", 20),
    ("High", "XSS", 15),
    ("High", "Brute Force", 10),
    ("Medium", "Brute Force", 15),
    ("Medium", "Suspicious", 12),
    ("Medium", "PortScan", 11),
    ("Low", "PortScan", 9),
    ("Low", "BENIGN", 10),
]


class AlertGenerator:
    def __init__(
        self,
        seed=GLOBAL_SEED,
        num_analysts=NUM_ANALYSTS,
        simulation_hours=SIMULATION_HOURS,
        day="Thursday",
        data_dir=None,
    ):
        if day not in REFERENCE_DATES:
            raise ValueError(f"Unknown day: {day}")
        if min(num_analysts, simulation_hours) <= 0:
            raise ValueError("Analysts and simulation hours must be positive.")

        self.seed = seed
        self.day = day
        self.simulation_hours = simulation_hours
        self.capacity_min = num_analysts * simulation_hours * 60
        self.processed_dir = Path(data_dir or BASE_DIR) / "data" / "preprocessed"

    def generate_base_pool(self):
        rng = np.random.default_rng(self.seed)
        alerts = []

        for severity, kind, count in ALERT_SPEC:
            _, risk, duration = ATTACK_ATTRS[kind]

            for _ in range(count):
                time = REFERENCE_DATES[self.day] + timedelta(
                    minutes=int(rng.integers(0, self.simulation_hours * 60))
                )
                alerts.append({
                    "alert_id": f"syn_{len(alerts):04d}",
                    "timestamp": time,
                    "severity": severity,
                    "attack_type": kind,
                    "investigation_time": duration,
                    "escalation_risk": risk,
                    "is_attack": int(kind != "BENIGN"),
                    "source_ip": (
                        f"10.{rng.integers(1, 255)}."
                        f"{rng.integers(1, 255)}.{rng.integers(1, 255)}"
                    ),
                    "dest_ip": f"192.168.{rng.integers(1, 100)}.{rng.integers(1, 255)}",
                    "day": self.day,
                })

        rng.shuffle(alerts)
        return alerts

    def build_alerts_for_load(self, target_load):
        if not np.isfinite(target_load) or target_load <= 0:
            raise ValueError("Target load must be positive and finite.")

        target = target_load * self.capacity_min
        pool = self.generate_base_pool()
        alerts, work = [], 0

        while work < target:
            alert = copy.deepcopy(pool[len(alerts) % len(pool)])
            alert["alert_id"] = f"syn_{len(alerts):04d}"
            alerts.append(alert)
            work += alert["investigation_time"]

        return alerts

    def save_to_csv(self, alerts, load=None):
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        suffix = "synthetic" if load is None else f"load_{load:.1f}x"
        path = self.processed_dir / f"alerts_{self.day.lower()}_{suffix}.csv"
        pd.DataFrame(alerts).to_csv(path, index=False)
        return path


def preprocess_raw_alerts(path, day):
    reference = REFERENCE_DATES[day]
    df = pd.read_csv(path)

    timestamps = pd.to_datetime(df["timestamp"], format="mixed", errors="raise")
    if timestamps.isna().any():
        raise ValueError("Alert timestamps must be present.")

    unknown = set(df["attack_type"].dropna()) - ATTACK_ATTRS.keys()
    if unknown or df["attack_type"].isna().any():
        raise ValueError(f"Unknown or missing attack types: {sorted(unknown)}")

    df["timestamp"] = timestamps.map(
        lambda timestamp: timestamp.replace(
            year=reference.year, month=reference.month, day=reference.day
        )
    )

    for index, column in enumerate(("severity", "escalation_risk", "investigation_time")):
        df[column] = df["attack_type"].map(lambda kind: ATTACK_ATTRS[kind][index])

    df["is_attack"] = df["attack_type"].ne("BENIGN").astype(int)
    df["day"] = day
    df = df.sort_values("timestamp", kind="stable", ignore_index=True)
    df["minutes_since_start"] = (
        (df["timestamp"] - df["timestamp"].min()).dt.total_seconds() / 60
    )

    return df


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=GLOBAL_SEED)
    parser.add_argument("--raw-dir", type=Path, help="Optional folder of existing alert CSVs.")
    args = parser.parse_args()

    for index, day in enumerate(REFERENCE_DATES):
        generator = AlertGenerator(seed=args.seed + index * 100_000, day=day)

        if args.raw_dir is None:
            path = generator.save_to_csv(generator.generate_base_pool())
        else:
            slug = day.lower()
            df = preprocess_raw_alerts(args.raw_dir / f"alerts_{slug}.csv", day)
            generator.processed_dir.mkdir(parents=True, exist_ok=True)
            path = generator.processed_dir / f"alerts_{slug}_final.csv"
            df.to_csv(path, index=False)

        print(f"Saved: {path}")


if __name__ == "__main__":
    main()
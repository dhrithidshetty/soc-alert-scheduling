"""
SOC Alert Generator — CIC-IDS2017 Aligned
Generates synthetic alerts scaled to hit a target load factor exactly.
Dates are aligned to the real CIC-IDS2017 dataset (Thursday 2017-07-06,
Friday 2017-07-07). All randomness is seeded for reproducibility.
"""

import copy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Reference dates — aligned to CIC-IDS2017
# ---------------------------------------------------------------------------
REFERENCE_DATES = {
    'Thursday': datetime(2017, 7, 6, 9, 0, 0),
    'Friday':   datetime(2017, 7, 7, 9, 0, 0),
}

# ---------------------------------------------------------------------------
# Attack-type attributes
# Covers both CIC-IDS2017 real labels and synthetic labels used in the dataset.
# ---------------------------------------------------------------------------
ATTACK_ATTRS: Dict[str, Dict] = {
    # Synthetic labels
    'APT Campaign':  {'severity': 'Critical', 'escalation_risk': 'High',   'investigation_time': 75},
    'Ransomware':    {'severity': 'Critical', 'escalation_risk': 'High',   'investigation_time': 70},
    'SQL Injection': {'severity': 'Critical', 'escalation_risk': 'High',   'investigation_time': 14},
    'Bot':           {'severity': 'Critical', 'escalation_risk': 'High',   'investigation_time': 12},
    'DDoS':          {'severity': 'High',     'escalation_risk': 'High',   'investigation_time': 20},
    'XSS':           {'severity': 'High',     'escalation_risk': 'High',   'investigation_time': 19},
    'Brute Force':   {'severity': 'Medium',   'escalation_risk': 'Medium', 'investigation_time': 35},
    'Suspicious':    {'severity': 'Medium',   'escalation_risk': 'Medium', 'investigation_time': 45},
    'PortScan':      {'severity': 'Low',      'escalation_risk': 'Low',    'investigation_time': 52},
    'BENIGN':        {'severity': 'Low',      'escalation_risk': 'Low',    'investigation_time':  5},
    # CIC-IDS2017 original labels (en-dash separator \x96)
    'Web Attack \x96 Brute Force':    {'severity': 'Medium',   'escalation_risk': 'Medium', 'investigation_time': 15},
    'Web Attack \x96 XSS':            {'severity': 'High',     'escalation_risk': 'High',   'investigation_time': 25},
    'Web Attack \x96 Sql Injection':  {'severity': 'Critical', 'escalation_risk': 'High',   'investigation_time': 40},
}

SLA_MAP = {
    'Critical': 240,
    'High':     360,
    'Medium':   480,
    'Low':      600,
}

# ---------------------------------------------------------------------------
# Alert spec — severity / attack-type / count
# Total: 120 alerts (5+3+12+8+20+15+10+15+12+11+9 = 120)
# ---------------------------------------------------------------------------
ALERT_SPEC = [
    ('Critical', 'APT Campaign',   5),
    ('Critical', 'Ransomware',     3),
    ('Critical', 'SQL Injection', 12),
    ('Critical', 'Bot',            8),
    ('High',     'DDoS',          20),
    ('High',     'XSS',           15),
    ('High',     'Brute Force',   10),
    ('Medium',   'Brute Force',   15),
    ('Medium',   'Suspicious',    12),
    ('Medium',   'PortScan',      11),
    ('Low',      'PortScan',       9),
    ('Low',      'BENIGN',        10),
]

assert sum(c for _, _, c in ALERT_SPEC) == 130, "ALERT_SPEC must sum to 130 alerts"


class AlertGenerator:
    """
    Generates a deterministic base pool of 120 alerts then scales it to
    hit a requested load factor by repeating the pool cyclically.

    Parameters
    ----------
    seed : int
        Random seed for timestamp jitter. Same seed always produces
        identical output.
    num_analysts : int
        Number of SOC analysts available.
    simulation_hours : int
        Length of the simulation window in hours.
    day : str
        'Thursday' or 'Friday' — sets the reference date and day label.
    data_dir : Path, optional
        Root directory for output. Defaults to two levels above this file.
    """

    def __init__(
        self,
        seed: int = 42,
        num_analysts: int = 5,
        simulation_hours: int = 10,
        day: str = 'Thursday',
        data_dir: Optional[Path] = None,
    ):
        if day not in REFERENCE_DATES:
            raise ValueError(f"day must be one of {list(REFERENCE_DATES.keys())}, got '{day}'")

        self.seed             = seed
        self.num_analysts     = num_analysts
        self.simulation_hours = simulation_hours
        self.day              = day
        self.reference_date   = REFERENCE_DATES[day]
        self.capacity_min     = num_analysts * simulation_hours * 60  # e.g. 3000 min

        base_dir = data_dir if data_dir is not None else Path(__file__).resolve().parents[2]
        self.processed_dir = base_dir / "data" / "preprocessed"
        self.processed_dir.mkdir(parents=True, exist_ok=True)

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def generate_base_pool(self) -> List[Dict]:
        """
        Build the canonical 120-alert pool with fixed investigation times
        and seeded timestamp jitter.

        Returns a list of dicts so it can be deep-copied and scaled freely.
        """
        rng     = np.random.default_rng(self.seed)
        alerts  = []
        counter = 0

        for severity, attack_type, count in ALERT_SPEC:
            attrs = ATTACK_ATTRS[attack_type]
            for _ in range(count):
                offset_min = int(rng.integers(0, self.simulation_hours * 60))
                ts = self.reference_date + timedelta(minutes=offset_min)
                alerts.append({
                    'alert_id':           f"syn_{counter:04d}",
                    'timestamp':          ts,
                    'attack_type':        attack_type,
                    'severity':           severity,
                    'investigation_time': attrs['investigation_time'],
                    'escalation_risk':    attrs['escalation_risk'],
                    'is_attack':          0 if attack_type == 'BENIGN' else 1,
                    'source_ip':          f"10.{rng.integers(1,255)}.{rng.integers(1,255)}.{rng.integers(1,255)}",
                    'dest_ip':            f"192.168.{rng.integers(1,100)}.{rng.integers(1,255)}",
                    'day':                self.day,
                })
                counter += 1

        # Shuffle so all attack types are distributed across cycles,
        # ensuring BENIGN and minority types appear proportionally.
        rng.shuffle(alerts)
        return alerts

    def build_alerts_for_load(self, target_load: float) -> List[Dict]:
        """
        Return a list of alert dicts whose total investigation time equals
        target_load × capacity, to within one alert's precision.

        Alerts are drawn from the base pool cyclically and re-indexed
        with unique IDs.
        """
        if target_load <= 0:
            raise ValueError(f"target_load must be positive, got {target_load}")

        target_work = target_load * self.capacity_min
        base_pool   = self.generate_base_pool()

        result:  List[Dict] = []
        total_w: float      = 0.0
        idx:     int        = 0
        counter: int        = 0

        while total_w < target_work:
            src   = base_pool[idx % len(base_pool)]
            alert = copy.deepcopy(src)
            alert['alert_id'] = f"syn_{counter:04d}"
            result.append(alert)
            total_w += alert['investigation_time']
            idx     += 1
            counter += 1

        # Trim the last alert only if removing it still satisfies the target
        if len(result) > 1 and total_w - result[-1]['investigation_time'] >= target_work:
            total_w -= result[-1]['investigation_time']
            result.pop()

        actual_load = total_w / self.capacity_min
        print(
            f"  [{self.day}] Load {target_load:.1f}x → {len(result)} alerts, "
            f"work={total_w:.0f}min, actual_load={actual_load:.3f}x"
        )
        return result

    def save_to_csv(self, alerts: List[Dict], load: float) -> Path:
        """Save alert list to a CSV file and return the path."""
        df  = pd.DataFrame(alerts)
        out = self.processed_dir / f"alerts_{self.day.lower()}_load_{load:.1f}x.csv"
        df.to_csv(out, index=False)
        print(f"  Saved → {out}")
        return out


# ---------------------------------------------------------------------------
# Preprocessing helper — for real CIC-IDS2017 derived files
# ---------------------------------------------------------------------------

def preprocess_raw_alerts(path: str | Path, day: str) -> pd.DataFrame:
    """
    Preprocess a raw CIC-IDS2017-derived alert CSV into the standard format.

    Steps:
      1. Parse and validate timestamps; correct date to match CIC-IDS2017.
      2. Assign severity, escalation_risk, investigation_time from ATTACK_ATTRS.
      3. Set is_attack (0 for BENIGN, 1 otherwise).
      4. Add minutes_since_start column.
      5. Validate day column matches timestamp day-of-week.

    Parameters
    ----------
    path : str or Path
        Path to the raw CSV file.
    day : str
        Expected day label ('Thursday' or 'Friday').

    Returns
    -------
    pd.DataFrame
        Cleaned and enriched DataFrame ready for simulation.
    """
    if day not in REFERENCE_DATES:
        raise ValueError(f"day must be one of {list(REFERENCE_DATES.keys())}, got '{day}'")

    df = pd.read_csv(path)
    df['timestamp'] = pd.to_datetime(df['timestamp'])

    # Correct date to match CIC-IDS2017 reference date for this day
    ref = REFERENCE_DATES[day]
    df['timestamp'] = df['timestamp'].apply(
        lambda t: t.replace(year=ref.year, month=ref.month, day=ref.day)
    )

    # Assign attributes per attack type
    unknown = set(df['attack_type'].unique()) - set(ATTACK_ATTRS.keys())
    if unknown:
        raise ValueError(f"Unknown attack types (add them to ATTACK_ATTRS): {unknown}")

    df['severity']           = df['attack_type'].map(lambda x: ATTACK_ATTRS[x]['severity'])
    df['escalation_risk']    = df['attack_type'].map(lambda x: ATTACK_ATTRS[x]['escalation_risk'])
    df['investigation_time'] = df['attack_type'].map(lambda x: ATTACK_ATTRS[x]['investigation_time'])
    df['is_attack']          = df['attack_type'].apply(lambda x: 0 if x == 'BENIGN' else 1)
    df['day']                = day

    # Sort by timestamp and compute minutes_since_start
    df = df.sort_values('timestamp').reset_index(drop=True)
    df['minutes_since_start'] = (
        (df['timestamp'] - df['timestamp'].min()).dt.total_seconds() / 60
    )

    # Validate
    ts_days = df['timestamp'].dt.day_name().unique()
    assert list(ts_days) == [day], f"Timestamp day mismatch after fix: {ts_days}"

    return df


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    # --- Synthetic generation ---
    for day in ('Thursday', 'Friday'):
        gen = AlertGenerator(seed=42, num_analysts=5, simulation_hours=10, day=day)
        for load in (0.8, 1.0, 1.2):
            alerts = gen.build_alerts_for_load(load)
            gen.save_to_csv(alerts, load)

    # --- Preprocess real CIC-IDS2017 files ---
    for day, raw_path in [
        ('Thursday', 'data/raw/alerts_thursday.csv'),
        ('Friday',   'data/raw/alerts_friday.csv'),
    ]:
        df = preprocess_raw_alerts(raw_path, day=day)
        out = Path('data/preprocessed') / f'alerts_{day.lower()}_final.csv'
        df.to_csv(out, index=False)
        print(f"Preprocessed {day}: {len(df)} rows → {out}")
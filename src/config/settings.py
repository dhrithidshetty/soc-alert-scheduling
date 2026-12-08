"""
Configuration settings - DETERMINISTIC FINAL
"""
from pathlib import Path

BASE_DIR           = Path(__file__).resolve().parents[2]
DATA_DIR           = BASE_DIR / "data"
RAW_DATA_DIR       = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "preprocessed"
RESULTS_DIR        = BASE_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)

# Simulation settings
SIMULATION_HOURS    = 10
NUM_ANALYSTS        = 5
TIME_STEP_MINUTES   = 1
DECISION_INTERVAL   = 2

# Global seed — change this to get different but still reproducible runs
GLOBAL_SEED = 42

# SLA thresholds in minutes
SLA_THRESHOLDS = {
    'Critical': 240,   # 4 h
    'High':     360,   # 6 h
    'Medium':   480,   # 8 h
    'Low':      600,   # 10 h
}

# Severity weights
SEVERITY_WEIGHTS = {
    'Critical': 4.0,
    'High':     3.0,
    'Medium':   2.0,
    'Low':      1.0,
}

# Attack type complexity (for reference)
ATTACK_COMPLEXITY = {
    'APT Campaign':  1.5,
    'Ransomware':    1.5,
    'SQL Injection': 1.3,
    'DDoS':          1.2,
    'Bot':           1.1,
    'XSS':           1.1,
    'Brute Force':   1.0,
    'PortScan':      0.9,
    'BENIGN':        0.5,
    'Suspicious':    0.9,
}

SAVE_RESULTS  = True
VERBOSE       = False

# Base alert pool size (scaled per load point)
BASE_ALERTS   = 120

# Load points to test in a single run
LOAD_POINTS   = [0.5, 1.0, 1.3, 1.6, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
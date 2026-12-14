# SOC Alert Scheduling Under Variable Workloads

A Python simulation project that compares different strategies for scheduling
security alerts in a Security Operations Center (SOC).

The simulation examines how scheduling policies perform when analysts have
limited capacity and the amount of incoming work increases.

## Problem

A SOC receives alerts that analysts must investigate. When many alerts arrive,
analysts may not have enough time to investigate everything immediately.

The order in which alerts are selected can affect:

- How long alerts wait before an analyst starts investigating them.
- How many alerts are started within their service-level agreement (SLA).
- How many investigations are completed.
- How many alerts remain queued or in progress.

This project compares scheduling policies under the same simulated workload
scenarios.

## Scheduling policies

The current simulation compares six policies:

1. **Random** — selects alerts using the baseline policy.
2. **FIFO** — prioritises alerts in arrival order.
3. **Priority** — selects alerts based on priority.
4. **Greedy urgency** — uses an urgency-based selection strategy.
5. **Weighted deadline** — uses a weighted scheduling strategy.
6. **Advanced greedy** — uses additional alert information to select work.

See the files in `src/agents/` for the exact implementation of each policy.

## Simulation setup

The default configuration uses:

| Setting | Value |
|---|---:|
| Analysts | 5 |
| Simulation duration | 10 hours |
| Total analyst capacity | 3,000 analyst-minutes |
| Alerts in the base pool | 120 |
| Workload levels | 0.5× to 5.0× |
| Number of workload levels | 11 |
| Default random seed | 42 |

For each workload level, the simulation scales the total requested
investigation time relative to available analyst capacity. The same scenario
is then evaluated across the scheduling policies.

The simulation includes two named scenarios: **Thursday** and **Friday**.
In demo mode, alerts are generated synthetically.

## Metrics and ranking

The program reports:

- Alerts started on time according to the SLA.
- Completed investigations.
- Alerts still in progress.
- Alerts remaining in the queue.
- Start-SLA compliance rate.
- Average waiting time.

For each workload, policies are ranked using the following order:

1. More alerts started on time.
2. More completed alerts.
3. Lower average waiting time.

The report uses the implemented ranking rules; the best policy under another
objective or weighting may differ.

## Project structure

```text
soc-alert-scheduling/
├── main.py
├── requirements.txt
└── src/
    ├── agents/
    ├── config/
    ├── environment/
    ├── heuristics/
    ├── preprocessing/
    ├── simulator/
    └── utils/
```

- `main.py` runs the experiments and generates reports.
- `src/agents/` contains scheduling policies.
- `src/config/` contains simulation settings.
- `src/preprocessing/` contains synthetic alert generation.
- `src/simulator/` contains scheduling and simulation logic.
- `src/utils/` contains alert and evaluation utilities.

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/dhrithidshetty/soc-alert-scheduling.git
cd soc-alert-scheduling
```

### 2. Create a virtual environment

On Windows:

```bash
python -m venv .venv
```

Activate it in Git Bash:

```bash
source .venv/Scripts/activate
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

## Run the simulation

To generate synthetic alerts in memory and run the comparison:

```bash
python main.py --demo
```

To run multiple seeds:

```bash
python main.py --demo --seeds 42 100 200
```

To select an output directory:

```bash
python main.py --demo --results-dir results
```

The program prints a ranked report for each workload and saves results as
**JSON** and **CSV** files in the results directory.

## Using preprocessed CSV files

To run without `--demo`, the program expects these files in
`data/preprocessed/` by default:

```text
alerts_thursday_synthetic.csv
alerts_friday_synthetic.csv
```

You can provide another directory using:

```bash
python main.py --data-dir path/to/preprocessed_data
```

The CSV files must contain the fields required by the preprocessing and
simulation code, including a valid `investigation_time`.

## Limitations

- The demo uses synthetic alert data; results should not be interpreted as
  measurements from a live SOC.
- Outcomes depend on the simulated workload, alert characteristics,
  assumptions, and selected random seeds.
- Policy rankings reflect the ranking criteria described above.

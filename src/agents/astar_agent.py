"""Greedy urgency policy using wait time, severity, and estimated duration."""

from src.agents.base_agent import BaseAgent
from src.config.settings import SEVERITY_WEIGHTS, SLA_THRESHOLDS


class GreedyUrgencyAgent(BaseAgent):
    def __init__(self):
        super().__init__("Greedy urgency")

    def _score(self, alert, current_time):
        wait = alert.calculate_wait_time(current_time)
        remaining = SLA_THRESHOLDS.get(alert.severity, 480) - wait
        duration = max(alert.investigation_time, 1)
        weight = SEVERITY_WEIGHTS.get(alert.severity, 2.0)

        if remaining <= 0:
            return 1e8 / duration
        if remaining < 60:
            urgency = 1e6
        elif remaining < 120:
            urgency = 5e4
        elif remaining < 240:
            urgency = 1e3
        else:
            urgency = 0

        return 1e4 * weight / duration + urgency * weight / remaining

    def choose_next_alert(self, backlog, current_time):
        return max(
            backlog,
            key=lambda alert: self._score(alert, current_time),
            default=None,
        )


# Older imports can still instantiate the renamed heuristic.
AStarAgent = GreedyUrgencyAgent
"""
Simple Advanced agent — EDF (Earliest Deadline First) — DETERMINISTIC FINAL
"""
from typing import List, Optional
from datetime import datetime
from src.agents.base_agent import BaseAgent
from src.utils.alert_objects import Alert

SLA_MAP    = {'Critical': 240, 'High': 360, 'Medium': 480, 'Low': 600}
SEV_WEIGHT = {'Critical': 4.0, 'High': 3.0, 'Medium': 2.0, 'Low': 1.0}


class SimpleAdvancedAgent(BaseAgent):
    def __init__(self):
        super().__init__("Simple Advanced")

    def _score(self, alert: Alert, current_time: datetime) -> float:
        wait_min  = alert.calculate_wait_time(current_time)
        remaining = SLA_MAP.get(alert.severity, 480) - wait_min
        sw        = SEV_WEIGHT.get(alert.severity, 2.0)
        if remaining <= 0:
            return 1e8
        return 1e6 * sw / remaining

    def choose_next_alert(self, backlog: List[Alert],
                          current_time: datetime) -> Optional[Alert]:
        if not backlog:
            return None
        return max(backlog, key=lambda a: self._score(a, current_time))
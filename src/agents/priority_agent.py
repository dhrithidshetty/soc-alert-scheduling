"""
Priority agent — WSPT (Weighted Shortest Processing Time) — DETERMINISTIC FINAL
"""
from typing import List, Optional
from datetime import datetime
from src.agents.base_agent import BaseAgent
from src.utils.alert_objects import Alert

SLA_MAP    = {'Critical': 240, 'High': 360, 'Medium': 480, 'Low': 600}
SEV_WEIGHT = {'Critical': 4.0, 'High': 3.0, 'Medium': 2.0, 'Low': 1.0}
ATTACK_BONUS = {
    'APT Campaign': 35, 'Ransomware': 32, 'SQL Injection': 28,
    'Bot': 25, 'DDoS': 20, 'XSS': 15, 'Brute Force': 10,
    'Suspicious': 6, 'PortScan': 3, 'BENIGN': 0,
}


class PriorityAgent(BaseAgent):
    def __init__(self):
        super().__init__("Priority")

    def _score(self, alert: Alert, current_time: datetime) -> float:
        wait_min  = alert.calculate_wait_time(current_time)
        remaining = SLA_MAP.get(alert.severity, 480) - wait_min
        inv       = max(alert.investigation_time, 1)
        sw        = SEV_WEIGHT.get(alert.severity, 2.0)
        attack    = ATTACK_BONUS.get(alert.attack_type, 5)
        if remaining <= 0:
            return (1e8 / inv) + attack
        return 1e6 * sw / (remaining * inv) + attack

    def choose_next_alert(self, backlog: List[Alert],
                          current_time: datetime) -> Optional[Alert]:
        if not backlog:
            return None
        return max(backlog, key=lambda a: self._score(a, current_time))
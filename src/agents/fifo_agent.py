"""
FIFO agent — DETERMINISTIC FINAL
"""
from typing import List, Optional
from datetime import datetime
from src.agents.base_agent import BaseAgent
from src.utils.alert_objects import Alert


class FIFOAgent(BaseAgent):
    def __init__(self):
        super().__init__("FIFO")

    def choose_next_alert(self, backlog: List[Alert],
                          current_time: datetime) -> Optional[Alert]:
        if not backlog:
            return None
        return min(backlog, key=lambda x: x.timestamp)
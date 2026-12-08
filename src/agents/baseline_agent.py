"""
Baseline / Random agent — DETERMINISTIC FINAL
Uses a seeded Random instance so results are identical each run.
"""
import random
from typing import List, Optional
from datetime import datetime
from src.agents.base_agent import BaseAgent
from src.utils.alert_objects import Alert


class BaselineAgent(BaseAgent):
    def __init__(self, seed: int = 42):
        super().__init__("Baseline")
        self.seed = seed
        self._rng = random.Random(seed)

    def choose_next_alert(self, backlog: List[Alert],
                          current_time: datetime) -> Optional[Alert]:
        if not backlog:
            return None
        return self._rng.choice(backlog)

    def reset(self):
        super().reset()
        self._rng = random.Random(self.seed)   # restore to exact initial state
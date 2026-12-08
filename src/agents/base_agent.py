"""
Base agent class
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime


class BaseAgent(ABC):
    """Abstract base class for all agents"""

    def __init__(self, name: str):
        self.name = name
        self.processed_count = 0
        self.total_wait_time = 0

    @abstractmethod
    def choose_next_alert(self, backlog: List, current_time: datetime) -> Optional:
        pass

    def update_metrics(self, alert, current_time: datetime):
        self.processed_count += 1
        wait_time = alert.calculate_wait_time(current_time)
        self.total_wait_time += wait_time

    def get_average_wait_time(self) -> float:
        if self.processed_count == 0:
            return 0
        return self.total_wait_time / self.processed_count

    def reset(self):
        self.processed_count = 0
        self.total_wait_time = 0

    def __str__(self) -> str:
        return f"{self.name} Agent"
"""
SOC environment wrapper for simulation
"""
from datetime import datetime, timedelta
from typing import List, Dict, Any
from src.utils.alert_objects import Alert


class SOCEnvironment:
    """Simplified SOC environment for agent testing"""
    
    def __init__(self, num_analysts: int = 3):
        self.num_analysts = num_analysts
        self.analysts = [{'busy_until': None} for _ in range(num_analysts)]
        self.current_time = None
    
    def reset(self, start_time: datetime):
        """Reset environment"""
        self.current_time = start_time
        for analyst in self.analysts:
            analyst['busy_until'] = None
    
    def step(self, time_delta: timedelta) -> List[int]:
        """Advance time and return available analysts"""
        self.current_time += time_delta
        
        # Free completed analysts
        available = []
        for i, analyst in enumerate(self.analysts):
            if analyst['busy_until'] and analyst['busy_until'] <= self.current_time:
                analyst['busy_until'] = None
            if analyst['busy_until'] is None:
                available.append(i)
        
        return available
    
    def assign_alert(self, alert: Alert, analyst_id: int) -> bool:
        """Assign alert to analyst"""
        if analyst_id >= len(self.analysts):
            return False
        
        analyst = self.analysts[analyst_id]
        if analyst['busy_until'] is not None:
            return False
        
        analyst['busy_until'] = self.current_time + timedelta(minutes=alert.investigation_time)
        return True
    
    def get_state(self) -> Dict[str, Any]:
        """Get current environment state"""
        return {
            'current_time': self.current_time,
            'available_analysts': [i for i, a in enumerate(self.analysts) if a['busy_until'] is None],
            'busy_analysts': [i for i, a in enumerate(self.analysts) if a['busy_until'] is not None]
        }
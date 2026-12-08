"""
Alert data classes and objects - DETERMINISTIC FINAL
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, List
import pandas as pd


@dataclass
class Alert:
    alert_id: str
    timestamp: datetime
    severity: str
    attack_type: str
    investigation_time: int
    escalation_risk: str = "Medium"
    is_attack: int = 1
    source_ip: Optional[str] = None
    dest_ip: Optional[str] = None
    day: Optional[str] = None
    features: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        self.wait_time_minutes: Optional[float] = None
        self.processing_start: Optional[datetime] = None
        self.processing_end: Optional[datetime] = None
        self.analyst_id: Optional[int] = None
        self.sla_met: Optional[bool] = None
        self.risk_score = self._calculate_risk_score()

    def _calculate_risk_score(self) -> float:
        severity_weights = {'Critical': 1.0, 'High': 0.7, 'Medium': 0.4, 'Low': 0.2}
        risk_weights     = {'High': 1.0, 'Medium': 0.6, 'Low': 0.3}
        attack_weights   = {
            'APT Campaign': 1.0, 'Ransomware': 1.0,
            'SQL Injection': 0.9, 'Bot': 0.8, 'DDoS': 0.8, 'XSS': 0.7,
            'Brute Force': 0.6, 'PortScan': 0.5, 'BENIGN': 0.1, 'Suspicious': 0.6
        }
        s = severity_weights.get(self.severity, 0.3)
        r = risk_weights.get(self.escalation_risk, 0.5)
        a = attack_weights.get(self.attack_type, 0.5)
        return (s * 0.5 + r * 0.3 + a * 0.2) * 100

    def calculate_wait_time(self, current_time: datetime) -> float:
        if self.processing_start:
            self.wait_time_minutes = (
                self.processing_start - self.timestamp).total_seconds() / 60
        else:
            self.wait_time_minutes = (
                current_time - self.timestamp).total_seconds() / 60
        return self.wait_time_minutes

    def check_sla(self, sla_thresholds: Dict[str, Any]) -> bool:
        if self.wait_time_minutes is None:
            return False
        threshold = sla_thresholds.get(self.severity, 480)
        if hasattr(threshold, 'total_seconds'):
            threshold_minutes = threshold.total_seconds() / 60
        else:
            threshold_minutes = float(threshold)
        self.sla_met = self.wait_time_minutes <= threshold_minutes
        return self.sla_met

    def to_dict(self) -> Dict[str, Any]:
        return {
            'alert_id':           self.alert_id,
            'timestamp':          self.timestamp,
            'severity':           self.severity,
            'attack_type':        self.attack_type,
            'investigation_time': self.investigation_time,
            'escalation_risk':    self.escalation_risk,
            'is_attack':          self.is_attack,
            'risk_score':         self.risk_score,
            'wait_time_minutes':  self.wait_time_minutes,
            'sla_met':            self.sla_met,
            'day':                self.day,
        }


@dataclass
class AlertBatch:
    alerts: List[Alert]

    def __len__(self) -> int:
        return len(self.alerts)

    def filter_by_severity(self, severity: str) -> List[Alert]:
        return [a for a in self.alerts if a.severity == severity]

    def filter_by_attack_type(self, attack_type: str) -> List[Alert]:
        return [a for a in self.alerts if a.attack_type == attack_type]

    def get_high_priority(self) -> List[Alert]:
        return [a for a in self.alerts if a.severity in ('Critical', 'High')]

    def sort_by_timestamp(self) -> 'AlertBatch':
        return AlertBatch(sorted(self.alerts, key=lambda x: x.timestamp))

    def sort_by_risk(self) -> 'AlertBatch':
        return AlertBatch(sorted(self.alerts, key=lambda x: x.risk_score, reverse=True))

    def to_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame([a.to_dict() for a in self.alerts])
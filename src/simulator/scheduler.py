"""
SOC Scheduler — DETERMINISTIC FINAL
- No stochastic environment: analysts are modelled as a simple pool.
- Timestamps are normalised to the simulation window.
- Results are 100% reproducible.
"""
import copy
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

from src.utils.alert_objects import Alert, AlertBatch
from src.agents.base_agent import BaseAgent
from src.config.settings import (
    NUM_ANALYSTS, SIMULATION_HOURS, TIME_STEP_MINUTES,
    DECISION_INTERVAL, SLA_THRESHOLDS
)


class AnalystPool:
    """Simple deterministic analyst pool — no randomness."""

    def __init__(self, num_analysts: int):
        self.num_analysts = num_analysts
        self.busy_until: List[Optional[datetime]] = [None] * num_analysts

    def reset(self, current_time: datetime):
        self.busy_until = [None] * self.num_analysts

    def get_available(self, current_time: datetime) -> List[int]:
        return [i for i, bu in enumerate(self.busy_until)
                if bu is None or bu <= current_time]

    def assign(self, analyst_id: int, alert: Alert, current_time: datetime):
        self.busy_until[analyst_id] = current_time + timedelta(
            minutes=alert.investigation_time)


class SOCScheduler:
    def __init__(self,
                 num_analysts: int = NUM_ANALYSTS,
                 simulation_hours: int = SIMULATION_HOURS,
                 time_step_minutes: int = TIME_STEP_MINUTES,
                 decision_interval: int = DECISION_INTERVAL):

        self.num_analysts     = num_analysts
        self.simulation_hours = simulation_hours
        self.time_step        = timedelta(minutes=time_step_minutes)
        self.decision_interval = decision_interval
        self.pool             = AnalystPool(num_analysts)

        self.alerts:    List[Alert] = []
        self.backlog:   List[Alert] = []
        self.completed: List[Alert] = []
        self.current_time: Optional[datetime] = None
        self.start_time:   Optional[datetime] = None
        self.end_time:     Optional[datetime] = None
        self.metrics:      Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def load_alerts_from_dicts(self, alert_dicts: List[Dict]) -> AlertBatch:
        alerts = []
        for d in alert_dicts:
            alert = Alert(
                alert_id=d['alert_id'],
                timestamp=pd.to_datetime(d['timestamp']),
                severity=d['severity'],
                attack_type=d['attack_type'],
                investigation_time=int(d['investigation_time']),
                escalation_risk=d.get('escalation_risk', 'Medium'),
                is_attack=int(d.get('is_attack', 1)),
                source_ip=d.get('source_ip', ''),
                dest_ip=d.get('dest_ip', ''),
                day=d.get('day', ''),
            )
            alerts.append(alert)
        return AlertBatch(alerts)

    def _normalize_timestamps(self, alerts: List[Alert], start_time: datetime):
        """Map alert timestamps into [start, start + 80% of sim window]."""
        if not alerts:
            return
        raw_times = [a.timestamp for a in alerts]
        t_min     = min(raw_times)
        t_max     = max(raw_times)
        raw_span  = (t_max - t_min).total_seconds()
        window_s  = self.simulation_hours * 3600 * 0.80

        for alert in alerts:
            if raw_span > 0:
                frac           = (alert.timestamp - t_min).total_seconds() / raw_span
                offset_seconds = frac * window_s
            else:
                offset_seconds = 0
            alert.timestamp = start_time + timedelta(seconds=offset_seconds)

    def setup_simulation(self, alert_dicts: List[Dict],
                         start_time: Optional[datetime] = None):
        self.alerts = []
        for d in alert_dicts:
            alert = Alert(
                alert_id=d['alert_id'],
                timestamp=pd.to_datetime(d['timestamp']),
                severity=d['severity'],
                attack_type=d['attack_type'],
                investigation_time=int(d['investigation_time']),
                escalation_risk=d.get('escalation_risk', 'Medium'),
                is_attack=int(d.get('is_attack', 1)),
                source_ip=d.get('source_ip', ''),
                dest_ip=d.get('dest_ip', ''),
                day=d.get('day', ''),
            )
            self.alerts.append(alert)

        if start_time is None:
            self.current_time = datetime.now().replace(
                hour=9, minute=0, second=0, microsecond=0)
        else:
            self.current_time = start_time

        self.start_time = self.current_time
        self.end_time   = self.current_time + timedelta(hours=self.simulation_hours)

        self._normalize_timestamps(self.alerts, self.current_time)

        self.backlog   = copy.deepcopy(self.alerts)
        self.completed = []
        self.pool.reset(self.current_time)

        total_work  = sum(a.investigation_time for a in self.alerts)
        capacity    = self.num_analysts * self.simulation_hours * 60
        self.metrics = {
            'total_alerts':      len(self.alerts),
            'processed_alerts':  0,
            'remaining_alerts':  len(self.alerts),
            'avg_wait_time':     0.0,
            'sla_compliance_rate': 0.0,
            'critical_handled':  0,
            'high_handled':      0,
            'medium_handled':    0,
            'low_handled':       0,
            'load_factor':       total_work / capacity,
            'severity_distribution': {},
        }

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run_simulation(self, agent: BaseAgent) -> Dict[str, Any]:
        agent.reset()
        step_count = 0

        while self.current_time < self.end_time and self.backlog:
            step_count      += 1
            self.current_time += self.time_step

            if step_count % self.decision_interval == 0:
                available_alerts = [a for a in self.backlog
                                    if a.timestamp <= self.current_time]
                available_analysts = self.pool.get_available(self.current_time)

                for analyst_id in available_analysts:
                    if not available_alerts:
                        break
                    selected = agent.choose_next_alert(
                        available_alerts, self.current_time)
                    if selected is None:
                        break

                    selected.processing_start = self.current_time
                    selected.calculate_wait_time(self.current_time)
                    selected.check_sla(SLA_THRESHOLDS)

                    self.pool.assign(analyst_id, selected, self.current_time)

                    self.backlog.remove(selected)
                    available_alerts.remove(selected)
                    self.completed.append(selected)

                    agent.update_metrics(selected, self.current_time)
                    self.metrics['processed_alerts'] += 1
                    self.metrics['remaining_alerts']  = len(self.backlog)

                    sev = selected.severity
                    if sev == 'Critical':   self.metrics['critical_handled'] += 1
                    elif sev == 'High':     self.metrics['high_handled']     += 1
                    elif sev == 'Medium':   self.metrics['medium_handled']   += 1
                    elif sev == 'Low':      self.metrics['low_handled']      += 1

        self._calculate_final_metrics()
        return self.metrics

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------

    def _calculate_final_metrics(self):
        if self.completed:
            total_wait = sum(a.wait_time_minutes or 0 for a in self.completed)
            self.metrics['avg_wait_time'] = total_wait / len(self.completed)
            sla_met = sum(1 for a in self.completed if a.sla_met is True)
            self.metrics['sla_compliance_rate'] = sla_met / len(self.completed) * 100
        else:
            self.metrics['avg_wait_time']       = 0.0
            self.metrics['sla_compliance_rate'] = 0.0

        sev_dist = {}
        for a in self.completed:
            sev_dist[a.severity] = sev_dist.get(a.severity, 0) + 1
        self.metrics['severity_distribution'] = sev_dist
"""Deterministic SOC scheduler with explicit alert lifecycle accounting."""

from datetime import datetime, timedelta

import pandas as pd

from src.config.settings import (
    DECISION_INTERVAL,
    NUM_ANALYSTS,
    SIMULATION_HOURS,
    SLA_THRESHOLDS,
    TIME_STEP_MINUTES,
)
from src.utils.alert_objects import Alert, AlertBatch


class AnalystPool:
    def __init__(self, num_analysts):
        self.num_analysts = num_analysts
        self.active = {}

    def reset(self, current_time):
        self.active.clear()

    def get_available(self, current_time):
        return [
            index for index in range(self.num_analysts)
            if index not in self.active
        ]

    def assign(self, analyst_id, alert, current_time):
        if analyst_id in self.active:
            raise RuntimeError("Cannot assign an alert to a busy analyst.")

        alert.analyst_id = analyst_id
        finish = current_time + timedelta(minutes=alert.investigation_time)
        self.active[analyst_id] = (alert, finish)

    def finish_due(self, current_time):
        completed = []

        for analyst_id, (alert, finish) in list(self.active.items()):
            if finish <= current_time:
                alert.processing_end = finish
                completed.append(alert)
                del self.active[analyst_id]

        return completed


class SOCScheduler:
    def __init__(
        self,
        num_analysts=NUM_ANALYSTS,
        simulation_hours=SIMULATION_HOURS,
        time_step_minutes=TIME_STEP_MINUTES,
        decision_interval=DECISION_INTERVAL,
    ):
        if min(num_analysts, simulation_hours, time_step_minutes, decision_interval) <= 0:
            raise ValueError("Scheduler settings must be positive.")

        self.num_analysts = num_analysts
        self.simulation_hours = simulation_hours
        self.time_step = timedelta(minutes=time_step_minutes)
        self.decision_interval = decision_interval
        self.pool = AnalystPool(num_analysts)
        self.start_time = None

    def load_alerts_from_dicts(self, alert_dicts):
        alerts = []

        for row in alert_dicts:
            timestamp = pd.to_datetime(row["timestamp"], utc=True)
            duration = float(row["investigation_time"])

            if pd.isna(timestamp) or duration < 1 or not duration.is_integer():
                raise ValueError(f"Invalid timestamp or duration for {row['alert_id']}")

            alerts.append(Alert(
                alert_id=str(row["alert_id"]),
                timestamp=timestamp.to_pydatetime(),
                severity=row["severity"],
                attack_type=row["attack_type"],
                investigation_time=int(duration),
                escalation_risk=row.get("escalation_risk", "Medium"),
                is_attack=int(row.get("is_attack", 1)),
                source_ip=row.get("source_ip", ""),
                dest_ip=row.get("dest_ip", ""),
                day=row.get("day", ""),
            ))

        return AlertBatch(alerts)

    def _normalize_timestamps(self):
        if not self.alerts:
            return

        first = min(alert.timestamp for alert in self.alerts)
        last = max(alert.timestamp for alert in self.alerts)
        raw_span = (last - first).total_seconds()
        window = self.simulation_hours * 3600 * 0.80

        for alert in self.alerts:
            offset = (
                (alert.timestamp - first).total_seconds() / raw_span
                if raw_span else 0
            )
            alert.timestamp = self.start_time + timedelta(seconds=offset * window)

    def setup_simulation(self, alert_dicts, start_time=None):
        self.alerts = self.load_alerts_from_dicts(alert_dicts).alerts
        if start_time is None:
            start_time = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)

        self.start_time = start_time
        self.current_time = start_time
        self.end_time = start_time + timedelta(hours=self.simulation_hours)
        self._normalize_timestamps()

        self.backlog = list(self.alerts)
        self.started = []
        self.completed = []
        self.metrics = {}
        self.pool.reset(start_time)

    def run_simulation(self, agent):
        if self.start_time is None:
            raise RuntimeError("Call setup_simulation before running the scheduler.")

        agent.reset()
        tick = 0

        while self.current_time < self.end_time:
            self.completed.extend(self.pool.finish_due(self.current_time))
            if not self.backlog and not self.pool.active:
                break

            if tick % self.decision_interval == 0:
                ready = [
                    alert for alert in self.backlog
                    if alert.timestamp <= self.current_time
                ]

                for analyst_id in self.pool.get_available(self.current_time):
                    if not ready:
                        break

                    alert = agent.choose_next_alert(ready, self.current_time)
                    if alert is None:
                        break

                    alert.processing_start = self.current_time
                    alert.calculate_wait_time(self.current_time)
                    alert.check_sla(SLA_THRESHOLDS)
                    self.pool.assign(analyst_id, alert, self.current_time)

                    ready.remove(alert)
                    self.backlog.remove(alert)
                    self.started.append(alert)
                    agent.update_metrics(alert, self.current_time)

            tick += 1
            self.current_time = min(self.current_time + self.time_step, self.end_time)

        self.completed.extend(self.pool.finish_due(self.end_time))
        return self._calculate_final_metrics()

    def _calculate_final_metrics(self):
        on_time = sum(alert.sla_met is True for alert in self.started)
        late = len(self.started) - on_time
        expired = sum(
            alert.timestamp + timedelta(minutes=SLA_THRESHOLDS.get(alert.severity, 480))
            <= self.end_time
            for alert in self.backlog
        )

        eligible = len(self.started) + expired
        completed = len(self.completed)
        severity = {
            name: sum(alert.severity == name for alert in self.completed)
            for name in SLA_THRESHOLDS
        }

        work = sum(alert.investigation_time for alert in self.alerts)
        capacity = self.num_analysts * self.simulation_hours * 60

        self.metrics = {
            "total_alerts": len(self.alerts),
            "started_alerts": len(self.started),
            "processed_alerts": completed,
            "completed_alerts": completed,
            "in_progress_alerts": len(self.pool.active),
            "queued_alerts": len(self.backlog),
            "remaining_alerts": len(self.alerts) - completed,
            "avg_wait_time": (
                sum(alert.wait_time_minutes for alert in self.started) / len(self.started)
                if self.started else None
            ),
            "sla_on_time": on_time,
            "sla_missed": late + expired,
            "sla_expired_unstarted": expired,
            "sla_pending": len(self.backlog) - expired,
            "sla_eligible": eligible,
            "sla_compliance_rate": 100 * on_time / eligible if eligible else None,
            "load_factor": work / capacity,
            "severity_distribution": severity,
            **{f"{name.lower()}_handled": count for name, count in severity.items()},
        }
        return self.metrics
"""
Stochastic SOC environment - FINAL VERSION with proper utilization
"""
import random
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from src.utils.alert_objects import Alert
from src.config.settings import NUM_ANALYSTS


class StochasticSOCEnvironment:
    """SOC environment with stochastic elements - FINAL"""

    def __init__(self,
                 num_analysts: int = NUM_ANALYSTS,
                 analyst_efficiency: float = 1.0,
                 mean_time_between_incidents: float = 240,
                 seed: Optional[int] = None):

        self.num_analysts = num_analysts
        self.analyst_efficiency = analyst_efficiency
        self.mean_time_between_incidents = mean_time_between_incidents

        if seed is not None:
            random.seed(seed)

        # Analyst states
        self.analysts = [
            {
                'id': i,
                'busy_until': None,
                'efficiency': random.uniform(0.9, 1.2) * analyst_efficiency,
                'fatigue': 0.0,
                'specialization': random.choice(['network', 'endpoint', 'cloud', 'general', 'malware']),
                'total_busy_time': 0.0,
                'alerts_processed': 0
            }
            for i in range(num_analysts)
        ]

        self.current_time = None
        self.next_incident_time = None
        self.incident_count = 0

        self.metrics = {
            'alerts_processed': 0,
            'total_wait_time': 0,
            'sla_violations': 0,
            'analyst_utilization': [0.0] * num_analysts,
            'escalated_alerts': 0,
            'false_positives': 0,
            'critical_processed': 0,
            'high_processed': 0,
            'medium_processed': 0,
            'low_processed': 0,
        }

    def reset(self, start_time: datetime):
        self.current_time = start_time
        self.next_incident_time = self._generate_next_incident_time()
        self.incident_count = 0

        for analyst in self.analysts:
            analyst['busy_until'] = None
            analyst['fatigue'] = 0.0
            analyst['total_busy_time'] = 0.0
            analyst['alerts_processed'] = 0

        self.metrics = {
            'alerts_processed': 0,
            'total_wait_time': 0,
            'sla_violations': 0,
            'analyst_utilization': [0.0] * self.num_analysts,
            'escalated_alerts': 0,
            'false_positives': 0,
            'critical_processed': 0,
            'high_processed': 0,
            'medium_processed': 0,
            'low_processed': 0,
        }

        return self.get_state()

    def _generate_next_incident_time(self) -> datetime:
        interval = random.expovariate(1.0 / self.mean_time_between_incidents)
        return self.current_time + timedelta(minutes=interval)

    def step(self, time_delta: timedelta, backlog: List[Alert]) -> Dict[str, Any]:
        events = []
        self.current_time += time_delta

        if self.current_time >= self.next_incident_time and random.random() < 0.3:
            incident = self._generate_incident()
            events.append(incident)
            self.next_incident_time = self._generate_next_incident_time()
            self.incident_count += 1

        self._update_fatigue(time_delta)

        freed = self._free_completed_analysts()
        if freed:
            events.append({
                'type': 'analyst_available',
                'analysts': freed,
                'timestamp': self.current_time
            })

        if random.random() < 0.01:
            random_events = self._generate_random_events(backlog)
            events.extend(random_events)

        return {
            'events': events,
            'state': self.get_state(),
            'available_analysts': self.get_available_analysts()
        }

    def _generate_incident(self) -> Dict[str, Any]:
        incident_types = ['Data Breach', 'Ransomware', 'APT Campaign', 'Insider Threat']
        return {
            'type': 'major_incident',
            'incident_type': random.choice(incident_types),
            'severity': 'Critical',
            'timestamp': self.current_time,
            'required_analysts': 1,
            'duration_hours': random.uniform(0.5, 1.0)
        }

    def _update_fatigue(self, time_delta: timedelta):
        for analyst in self.analysts:
            if analyst['busy_until']:
                inc = time_delta.total_seconds() / 3600 * 0.03
                analyst['fatigue'] = min(0.5, analyst['fatigue'] + inc)
            else:
                dec = time_delta.total_seconds() / 3600 * 0.1
                analyst['fatigue'] = max(0.0, analyst['fatigue'] - dec)

    def _free_completed_analysts(self) -> List[int]:
        freed = []
        for analyst in self.analysts:
            if analyst['busy_until'] and analyst['busy_until'] <= self.current_time:
                analyst['busy_until'] = None
                freed.append(analyst['id'])
        return freed

    def _generate_random_events(self, backlog: List[Alert]) -> List[Dict[str, Any]]:
        events = []
        if backlog and random.random() < 0.01:
            alert = random.choice(backlog)
            if alert.severity != 'Critical':
                events.append({
                    'type': 'alert_escalation',
                    'alert_id': alert.alert_id,
                    'old_severity': alert.severity,
                    'new_severity': 'High' if alert.severity == 'Medium' else 'Critical',
                    'timestamp': self.current_time
                })
                self.metrics['escalated_alerts'] += 1

        if random.random() < 0.01:
            events.append({
                'type': 'false_positive',
                'timestamp': self.current_time,
                'description': 'Benign traffic misclassified'
            })
            self.metrics['false_positives'] += 1

        return events

    def assign_analyst(self, alert: Alert, analyst_id: Optional[int] = None) -> bool:
        available = self.get_available_analysts()
        if not available:
            return False

        if analyst_id is not None and analyst_id in [a['id'] for a in available]:
            analyst = next(a for a in self.analysts if a['id'] == analyst_id)
        else:
            analyst = min(available, key=lambda x: x['fatigue'])

        base_time = alert.investigation_time
        efficiency_factor = analyst['efficiency'] * (1 - analyst['fatigue'] * 0.2)
        actual_time = max(base_time / efficiency_factor, 5)

        analyst['busy_until'] = self.current_time + timedelta(minutes=actual_time)
        analyst['total_busy_time'] += actual_time
        analyst['alerts_processed'] += 1

        self.metrics['alerts_processed'] += 1
        self.metrics['analyst_utilization'][analyst['id']] = analyst['total_busy_time']

        return True

    def get_available_analysts(self) -> List[Dict[str, Any]]:
        return [a for a in self.analysts if a['busy_until'] is None or a['busy_until'] <= self.current_time]

    def get_state(self) -> Dict[str, Any]:
        return {
            'current_time': self.current_time,
            'num_analysts_available': len(self.get_available_analysts()),
            'analyst_fatigue': [a['fatigue'] for a in self.analysts],
            'analyst_stats': [{'id': a['id'], 'processed': a['alerts_processed'],
                                'total_time': a['total_busy_time']} for a in self.analysts],
            'incident_count': self.incident_count,
            'next_incident_time': self.next_incident_time,
            'metrics': self.metrics.copy()
        }

    def update_metrics_from_alert(self, alert: Alert):
        if alert.wait_time_minutes:
            self.metrics['total_wait_time'] += alert.wait_time_minutes

        if alert.severity == 'Critical':
            self.metrics['critical_processed'] += 1
        elif alert.severity == 'High':
            self.metrics['high_processed'] += 1
        elif alert.severity == 'Medium':
            self.metrics['medium_processed'] += 1
        elif alert.severity == 'Low':
            self.metrics['low_processed'] += 1

        if alert.sla_met is False:
            self.metrics['sla_violations'] += 1
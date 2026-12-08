"""
Metrics calculation and comparison — DETERMINISTIC FINAL
"""
import json
import pandas as pd
from typing import Dict, Any
from datetime import datetime


class MetricsCalculator:

    @staticmethod
    def compare_results(results: Dict[str, Dict[str, Any]]) -> str:
        sep = '─' * 95
        lines = [sep, "COMPARISON TABLE", sep,
                 f"{'Agent':<18} {'Processed':<10} {'AvgWait':>9} {'SLA%':>8} "
                 f"{'Critical':>10} {'High':>6} {'Med':>6} {'Low':>6} {'Remain':>8}",
                 sep]
        for name, m in results.items():
            lines.append(
                f"{name:<18} "
                f"{m.get('processed_alerts',0):<10} "
                f"{m.get('avg_wait_time',0):>9.1f} "
                f"{m.get('sla_compliance_rate',0):>7.1f}% "
                f"{m.get('critical_handled',0):>10} "
                f"{m.get('high_handled',0):>6} "
                f"{m.get('medium_handled',0):>6} "
                f"{m.get('low_handled',0):>6} "
                f"{m.get('remaining_alerts',0):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def calculate_improvements(baseline: Dict[str, Any],
                                agent: Dict[str, Any]) -> Dict[str, float]:
        imp = {}
        bw = baseline.get('avg_wait_time', 0)
        aw = agent.get('avg_wait_time', 0)
        bs = baseline.get('sla_compliance_rate', 0)
        as_ = agent.get('sla_compliance_rate', 0)
        bp = baseline.get('processed_alerts', 0)
        ap = agent.get('processed_alerts', 0)
        if bw > 0:
            imp['wait_time_improvement']   = (bw - aw) / bw * 100
        if bs > 0:
            imp['sla_improvement']         = (as_ - bs) / bs * 100
        if bp > 0:
            imp['throughput_improvement']  = (ap - bp) / bp * 100
        return imp

    @staticmethod
    def generate_summary_report(all_load_results: Dict[float, Dict[str, Dict[str, Any]]]) -> str:
        lines = ["=" * 80, "MULTI-LOAD SIMULATION SUMMARY", "=" * 80]
        for load, results in sorted(all_load_results.items()):
            lines.append(f"\n{'─'*80}")
            lines.append(f"  LOAD {load:.1f}x")
            lines.append(f"{'─'*80}")
            lines.append(MetricsCalculator.compare_results(results))
        return "\n".join(lines)

    @staticmethod
    def save_results(results: Dict, filename: str):
        try:
            def ser(obj):
                if isinstance(obj, datetime):
                    return obj.isoformat()
                raise TypeError
            with open(filename, 'w') as f:
                json.dump(results, f, indent=2, default=ser)
            print(f"✓ Results saved to: {filename}")
        except Exception as e:
            print(f"Error saving results: {e}")

    @staticmethod
    def export_to_csv(all_load_results: Dict, filename: str):
        try:
            records = []
            for load, results in all_load_results.items():
                for agent_name, metrics in results.items():
                    rec = {'load_factor': load, 'agent': agent_name}
                    rec.update({k: v for k, v in metrics.items()
                                if not isinstance(v, (dict, list))})
                    records.append(rec)
            pd.DataFrame(records).to_csv(filename, index=False)
            print(f"✓ CSV exported to: {filename}")
        except Exception as e:
            print(f"Error exporting CSV: {e}")
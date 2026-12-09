"""Optional alert-priority scoring. The benchmark uses its rule-based agents."""

import math
import pickle
from pathlib import Path

import numpy as np


FEATURE_ORDER = [
    "severity_critical",
    "severity_high",
    "severity_medium",
    "severity_low",
    "wait_hours",
    "investigation_time",
    "risk_high",
    "is_attack",
    "hour_of_day",
    "day_of_week",
]


class MLHeuristic:
    def __init__(self, model_path=None):
        self.model = None
        self.feature_scaler = None
        self.model_type = "rule_based"

        if model_path is not None:
            self.load_model(model_path)

    def predict_priority(self, features):
        if self.model is None:
            return self._rule_based_prediction(features)

        matrix = np.array(
            [[float(features.get(name, 0)) for name in FEATURE_ORDER]],
            dtype=float,
        )

        if self.feature_scaler is not None:
            matrix = self.feature_scaler.transform(matrix)

        result = np.asarray(self.model.predict(matrix), dtype=float)
        if result.size != 1 or not np.isfinite(result).all():
            raise ValueError("Expected one finite priority prediction.")

        return float(result.reshape(-1)[0])

    def _rule_based_prediction(self, features):
        score = next(
            (
                weight
                for name, weight in zip(FEATURE_ORDER[:4], [100, 70, 40, 15])
                if features.get(name) == 1
            ),
            0,
        )

        wait_hours = max(0, float(features.get("wait_hours", 0)))
        limit = math.log(50 / 15)
        score += 15 * math.exp(min(wait_hours * 0.7, limit))
        score -= 0.4 * float(features.get("investigation_time", 30))

        if features.get("risk_high") == 1:
            score += 25
        if features.get("is_attack") == 1:
            score += 20
        if 9 <= float(features.get("hour_of_day", 12)) <= 17:
            score *= 1.1

        return float(score)

    def load_model(self, model_path):
        # Pickle files must come from a trusted source.
        with Path(model_path).open("rb") as stream:
            data = pickle.load(stream)

        model = data["model"]
        if not callable(getattr(model, "predict", None)):
            raise ValueError("The artifact must contain a model with predict().")

        self.model = model
        self.feature_scaler = data.get("scaler")
        self.model_type = "ml"

    def save_model(self, model_path):
        if self.model is None:
            raise RuntimeError("Load a trained model before saving an artifact.")

        with Path(model_path).open("wb") as stream:
            pickle.dump(
                {"model": self.model, "scaler": self.feature_scaler},
                stream,
            )
"""
ML-based heuristic functions for alert prioritization
"""
import numpy as np
from typing import Dict, Any
import pickle
from pathlib import Path


class MLHeuristic:
    """Machine learning heuristic for alert scoring"""
    
    def __init__(self, model_path: str = None):
        self.model = None
        self.feature_scaler = None
        
        if model_path and Path(model_path).exists():
            self.load_model(model_path)
        else:
            self._initialize_simple_model()
    
    def _initialize_simple_model(self):
        """Initialize simple rule-based model if no ML model is available"""
        self.model_type = 'rule_based'
    
    def predict_priority(self, features: Dict[str, Any]) -> float:
        """Predict priority score for an alert"""
        
        if self.model_type == 'rule_based':
            return self._rule_based_prediction(features)
        else:
            # For actual ML model
            return self._ml_prediction(features)
    
    def _rule_based_prediction(self, features: Dict[str, Any]) -> float:
        """Rule-based priority prediction"""
        score = 0
        
        # Severity contribution
        if features.get('severity_critical', 0) == 1:
            score += 100
        elif features.get('severity_high', 0) == 1:
            score += 70
        elif features.get('severity_medium', 0) == 1:
            score += 40
        elif features.get('severity_low', 0) == 1:
            score += 15
        
        # Wait time bonus (exponential)
        wait_hours = features.get('wait_hours', 0)
        score += min(np.exp(wait_hours * 0.7) * 15, 50)
        
        # Investigation time penalty
        inv_time = features.get('investigation_time', 30)
        score -= inv_time * 0.4
        
        # Risk bonus
        if features.get('risk_high', 0) == 1:
            score += 25
        
        # Attack bonus
        if features.get('is_attack', 0) == 1:
            score += 20
        
        # Time of day adjustment (higher priority during business hours)
        hour = features.get('hour_of_day', 12)
        if 9 <= hour <= 17:  # Business hours
            score *= 1.1
        
        return score
    
    def _ml_prediction(self, features: Dict[str, Any]) -> float:
        """ML model prediction"""
        # Convert features to array
        feature_vector = self._extract_feature_vector(features)
        
        if self.feature_scaler:
            feature_vector = self.feature_scaler.transform([feature_vector])[0]
        
        # Predict (placeholder - would use actual model)
        prediction = np.random.normal(50, 20)  # Placeholder
        
        return float(prediction)
    
    def _extract_feature_vector(self, features: Dict[str, Any]) -> np.ndarray:
        """Extract feature vector from features dict"""
        # Define feature order
        feature_order = [
            'severity_critical',
            'severity_high',
            'severity_medium',
            'severity_low',
            'wait_hours',
            'investigation_time',
            'risk_high',
            'is_attack',
            'hour_of_day',
            'day_of_week'
        ]
        
        return np.array([features.get(f, 0) for f in feature_order])
    
    def load_model(self, model_path: str):
        """Load trained ML model"""
        try:
            with open(model_path, 'rb') as f:
                data = pickle.load(f)
                self.model = data['model']
                self.feature_scaler = data.get('scaler', None)
                self.model_type = 'ml'
            print(f"Loaded ML model from {model_path}")
        except Exception as e:
            print(f"Error loading ML model: {e}")
            self._initialize_simple_model()
    
    def save_model(self, model_path: str):
        """Save trained ML model"""
        if self.model:
            data = {
                'model': self.model,
                'scaler': self.feature_scaler
            }
            with open(model_path, 'wb') as f:
                pickle.dump(data, f)
            print(f"Saved ML model to {model_path}")
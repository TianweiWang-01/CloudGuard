"""Dependency-free inference for trusted JSON models exported by scripts/train.py."""
import json
import math
from pathlib import Path

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / 'models/model.json'

class Predictor:
    def __init__(self, path=DEFAULT_MODEL):
        self.model = json.loads(Path(path).read_text())
        self.features = self.model['features']

    def predict(self, features):
        if set(features) != set(self.features):
            raise ValueError('Features must match model schema exactly; Class must not be included')
        values = [float(features[name]) for name in self.features]
        if not all(math.isfinite(value) for value in values):
            raise ValueError('Features must be finite numbers')
        model = self.model
        if model['type'] == 'logistic_regression':
            z = model['intercept'] + sum(
                ((x - mean) / scale) * coef for x, mean, scale, coef in
                zip(values, model['mean'], model['scale'], model['coef']))
            score = 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))
        elif model['type'] == 'random_forest':
            # sklearn's decision trees cast input features to float32.
            import struct
            values = [struct.unpack('f', struct.pack('f', x))[0] for x in values]
            total = 0.0
            for tree in model['trees']:
                node = 0
                while tree['left'][node] != -1:
                    node = (tree['left'][node] if values[tree['feature'][node]] <= tree['threshold'][node]
                            else tree['right'][node])
                total += tree['probability'][node]
            score = total / len(model['trees'])
        else:
            raise ValueError('Unsupported model type')
        return {'score': score, 'prediction': int(score >= model['threshold']),
                'model_version': model['model_version']}

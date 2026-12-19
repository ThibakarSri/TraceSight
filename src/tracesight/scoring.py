"""Portable frozen logistic scorer, trained on development groups only."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
from .features import FEATURES


@dataclass(frozen=True)
class FrozenScorer:
    medians: tuple
    means: tuple
    scales: tuple
    coefficients: tuple
    intercept: float
    training_reference: str

    def __post_init__(self):
        n = len(FEATURES)
        if (len(self.medians) != n or any(len(x) != 2*n for x in
                (self.means, self.scales, self.coefficients))
                or not all(math.isfinite(x) for x in (*self.medians, *self.means,
                    *self.scales, *self.coefficients, self.intercept))
                or any(s <= 0 for s in self.scales) or not self.training_reference):
            raise ValueError('Invalid frozen scorer')

    def predict(self, rows):
        result = {}
        for service, row in rows.items():
            raw = _values(row)
            vector = [m if v is None else v for m, v in zip(self.medians, raw)]
            vector += [float(v is None) for v in raw]
            z = self.intercept + sum(c * ((v-m)/s) for c, v, m, s in
                                    zip(self.coefficients, vector, self.means, self.scales))
            result[service] = 1/(1+math.exp(-z)) if z >= 0 else math.exp(z)/(1+math.exp(z))
        return result

    def payload(self):
        return {'schema': 'tracesight-lr-v1', 'features': list(FEATURES), **asdict(self)}

    def digest(self):
        return sha256(json.dumps(self.payload(), sort_keys=True, allow_nan=False).encode()).hexdigest()

    @classmethod
    def from_payload(cls, data):
        if data.get('schema') != 'tracesight-lr-v1' or data.get('features') != list(FEATURES):
            raise ValueError('Scorer schema mismatch')
        return cls(**{k: v for k, v in data.items() if k not in {'schema', 'features'}})


def _values(row):
    if set(row) != set(FEATURES):
        raise ValueError('Feature schema mismatch')
    values = [row[k] for k in FEATURES]
    if any(v is not None and not math.isfinite(v) for v in values):
        raise ValueError('Nonfinite feature')
    return values


def fit(rows, targets, *, training_reference, c=1.0):
    """Fit training rows only; labels are not accepted by predict()."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from statistics import median
    raw = [_values(r) for r in rows]
    if len(raw) != len(targets) or set(targets) != {0, 1} or not math.isfinite(c) or c <= 0:
        raise ValueError('Need aligned binary training targets and positive regularization')
    meds = tuple(float(median(v)) if v else 0.0 for v in
                 ([r[i] for r in raw if r[i] is not None] for i in range(len(FEATURES))))
    x = np.array([[m if v is None else v for m, v in zip(meds, r)] +
                  [float(v is None) for v in r] for r in raw])
    scaler = StandardScaler().fit(x)
    lr = LogisticRegression(C=c, class_weight='balanced', random_state=0, max_iter=1000)
    lr.fit(scaler.transform(x), targets)
    return FrozenScorer(meds, tuple(map(float, scaler.mean_)), tuple(map(float, scaler.scale_)),
                        tuple(map(float, lr.coef_[0])), float(lr.intercept_[0]), training_reference)

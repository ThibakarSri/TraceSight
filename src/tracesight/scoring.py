"""Portable frozen logistic scorer, trained on development groups only."""

import json
import math
from dataclasses import asdict, dataclass
from hashlib import sha256

from .features import FEATURES
from .window_features import WINDOW_FEATURES

SCHEMAS = {"tracesight-lr-v1": FEATURES, "tracesight-window-lr-v2": WINDOW_FEATURES}


@dataclass(frozen=True)
class FrozenScorer:
    medians: tuple
    means: tuple
    scales: tuple
    coefficients: tuple
    intercept: float
    training_reference: str
    schema: str = "tracesight-lr-v1"

    def __post_init__(self):
        if self.schema not in SCHEMAS:
            raise ValueError("Unknown scorer schema")
        n = len(SCHEMAS[self.schema])
        if (
            len(self.medians) != n
            or any(len(x) != 2 * n for x in (self.means, self.scales, self.coefficients))
            or not all(
                math.isfinite(x)
                for x in (
                    *self.medians,
                    *self.means,
                    *self.scales,
                    *self.coefficients,
                    self.intercept,
                )
            )
            or any(s <= 0 for s in self.scales)
            or not self.training_reference
        ):
            raise ValueError("Invalid frozen scorer")

    def explain(self, rows):
        """Return exact additive contributions in log-odds space."""
        names = SCHEMAS[self.schema]
        labels = (*names, *(f"{key}_missing" for key in names))
        result = {}
        for service, row in rows.items():
            raw = _values(row, names)
            vector = [m if v is None else v for m, v in zip(self.medians, raw)]
            vector += [float(v is None) for v in raw]
            terms = {
                key: c * ((v - m) / s)
                for key, c, v, m, s in zip(
                    labels, self.coefficients, vector, self.means, self.scales, strict=True
                )
            }
            z = self.intercept + sum(terms.values())
            score = 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))
            result[service] = {
                "intercept": self.intercept,
                "contributions": terms,
                "log_odds": z,
                "score": score,
            }
        return result

    def predict(self, rows):
        return {s: detail["score"] for s, detail in self.explain(rows).items()}

    def payload(self):
        return {"features": list(SCHEMAS[self.schema]), **asdict(self)}

    def digest(self):
        return sha256(
            json.dumps(self.payload(), sort_keys=True, allow_nan=False).encode()
        ).hexdigest()

    @classmethod
    def from_payload(cls, data):
        if data.get("schema") not in SCHEMAS or data.get("features") != list(
            SCHEMAS[data["schema"]]
        ):
            raise ValueError("Scorer schema mismatch")
        return cls(**{k: v for k, v in data.items() if k != "features"})


def _values(row, names):
    if set(row) != set(names):
        raise ValueError("Feature schema mismatch")
    values = [row[k] for k in names]
    if any(v is not None and not math.isfinite(v) for v in values):
        raise ValueError("Nonfinite feature")
    return values


def fit(rows, targets, *, training_reference, c=1.0, schema="tracesight-lr-v1"):
    """Fit training rows only; labels are not accepted by predict()."""
    from statistics import median

    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    names = SCHEMAS[schema]
    raw = [_values(r, names) for r in rows]
    if len(raw) != len(targets) or set(targets) != {0, 1} or not math.isfinite(c) or c <= 0:
        raise ValueError("Need aligned binary training targets and positive regularization")
    meds = tuple(
        float(median(v)) if v else 0.0
        for v in ([r[i] for r in raw if r[i] is not None] for i in range(len(names)))
    )
    x = np.array(
        [
            [m if v is None else v for m, v in zip(meds, r)] + [float(v is None) for v in r]
            for r in raw
        ]
    )
    scaler = StandardScaler().fit(x)
    lr = LogisticRegression(C=c, class_weight="balanced", random_state=0, max_iter=1000)
    lr.fit(scaler.transform(x), targets)
    return FrozenScorer(
        meds,
        tuple(map(float, scaler.mean_)),
        tuple(map(float, scaler.scale_)),
        tuple(map(float, lr.coef_[0])),
        float(lr.intercept_[0]),
        training_reference,
        schema,
    )

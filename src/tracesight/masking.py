"""Deterministic intervention plans independent of labels and model scores."""

from collections.abc import Iterable
from hashlib import sha256
from math import isfinite

from .resolve import Review, resolve
from .telemetry import Case


def completion_mask(case: Case, reviews: Iterable[Review]) -> tuple[str, ...]:
    """Remove only approved successes. Generic completion-like text is ineligible."""
    return tuple(
        sorted(
            r.log.source
            for r in resolve(case, reviews)
            if r.witness and r.witness.event == "operation_succeeded"
        )
    )


def client_mask(case: Case, fraction: float, seed: int) -> tuple[str, ...]:
    """Bernoulli sampling by physical source, invariant to iteration order."""
    if not isfinite(fraction) or not 0 <= fraction <= 1 or type(seed) is not int:
        raise ValueError("Expected a fraction in [0,1] and an integer seed")

    def selected(source):
        key = f"{seed}|{case.incident}|{source}".encode()
        draw = int.from_bytes(sha256(key).digest()[:8], "big")
        return draw < fraction * 2**64

    return tuple(
        sorted(s.source for s in case.spans if s.kind.casefold() == "client" and selected(s.source))
    )

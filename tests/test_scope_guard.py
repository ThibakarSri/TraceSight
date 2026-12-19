from dataclasses import replace

import pytest

from tracesight.witnesses import Scope, Witness, constraints_for

SCOPE = Scope("case", "payment", "r1", "s1", "charge", "attempt-1")


@pytest.mark.parametrize("field", Scope.__annotations__)
@pytest.mark.parametrize("invalid", ["", "  ", None, "000", "unknown", " A1", "null"])
def test_equal_invalid_scopes_cannot_certify(field, invalid):
    scope = replace(SCOPE, **{field: invalid})
    event = Witness(scope, "handler_started", "row", "rule", True)
    assert constraints_for(scope, "p", [event]) == []


@pytest.mark.parametrize("change", [{"verified": "false"}, {"source": " "},
                                    {"semantic_reference": " "}, {"source": None}])
def test_missing_evidence_or_invalid_verification(change):
    event = Witness(SCOPE, "handler_started", "row", "rule", True)
    assert not constraints_for(SCOPE, "p", [replace(event, **change)])

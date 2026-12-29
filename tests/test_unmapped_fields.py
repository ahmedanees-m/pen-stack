"""Constraints submitted under a key nothing reads are reported, not discarded.

``Design`` accepts extra keys so the model stays forward-compatible with new dimensions. A key outside
``RECOGNISED_EXTRA_FIELDS`` is carried but never evaluated, so a constraint spelled any other way than a
declared field or a recognised extra would be accepted and left unenforced. These tests pin the two
behaviours that make such a constraint visible: it is named on ``Verdict.unmapped_fields`` and raised as an
``unmapped_constraint`` scope flag, and under strict mode it rejects the design instead.
"""
from __future__ import annotations

import pytest

from pen_stack.rules.schema import RECOGNISED_EXTRA_FIELDS
from pen_stack.safety.gate import _SIGNAL_LIST_FIELDS, _SIGNAL_TEXT_FIELDS
from pen_stack.verify.service import verify

BASE = {"write_type": "insertion", "gene": "AAVS1", "cargo_bp": 3000,
        "writer_family": "bridge_IS110", "cell_type": "k562"}


def test_unrecognised_key_is_named_on_the_verdict():
    v = verify({**BASE, "max_offtarget_sites": 2})
    assert v.unmapped_fields == ["max_offtarget_sites"]
    flags = [f for f in v.scope_flags if f.get("kind") == "unmapped_constraint"]
    assert len(flags) == 1
    assert flags[0]["fields"] == ["max_offtarget_sites"]


def test_recognised_key_is_not_reported():
    v = verify({**BASE, "cargo_function": "reporter"})
    assert v.unmapped_fields == []
    assert not [f for f in v.scope_flags if f.get("kind") == "unmapped_constraint"]


def test_declared_field_is_not_reported():
    v = verify({**BASE, "delivery_vehicle": "AAV"})
    assert v.unmapped_fields == []


def test_several_unrecognised_keys_are_sorted():
    v = verify({**BASE, "zz_limit": 1, "aa_limit": 2})
    assert v.unmapped_fields == ["aa_limit", "zz_limit"]


def test_strict_mode_rejects_the_design():
    v = verify({**BASE, "max_offtarget_sites": 2}, strict_fields=True)
    assert v.legal is False
    assert [x["rule_id"] for x in v.violations] == ["schema.unmapped_field"]
    assert v.unmapped_fields == ["max_offtarget_sites"]


def test_strict_mode_passes_a_clean_design():
    v = verify({**BASE, "cargo_function": "reporter"}, strict_fields=True)
    assert v.legal is not False or [x["rule_id"] for x in v.violations] != ["schema.unmapped_field"]


def test_strict_mode_follows_the_environment(monkeypatch):
    monkeypatch.setenv("PEN_STACK_STRICT_FIELDS", "1")
    v = verify({**BASE, "max_offtarget_sites": 2})
    assert v.legal is False
    assert v.unmapped_fields == ["max_offtarget_sites"]


@pytest.mark.parametrize("field", _SIGNAL_TEXT_FIELDS + _SIGNAL_LIST_FIELDS)
def test_every_screened_field_is_recognised(field):
    """A field the biosecurity gate reads must never be reported as unmapped."""
    assert field in RECOGNISED_EXTRA_FIELDS or field == "cargo_seq"


def test_verdict_survives_serialisation():
    """The report crosses the REST and MCP boundary, where a caller receives plain JSON."""
    v = verify({**BASE, "max_offtarget_sites": 2})
    payload = v.model_dump()
    assert payload["unmapped_fields"] == ["max_offtarget_sites"]
    assert any(f.get("kind") == "unmapped_constraint" for f in payload["scope_flags"])

"""What provenance survives the external interfaces.

The no-fabrication invariant is a property of the frozen in-process types. Across REST and MCP a caller
receives plain JSON, so the type-level guarantee does not cross the boundary. These tests record both halves
as executable fact: the provenance a caller can still read and act on after serialisation, and the property
that is genuinely lost, namely immutability of the returned object.
"""
from __future__ import annotations

import pytest

from pen_stack.verify import verify

_PERM = "ACGTGACCTAGGCTAGCTAGGTCAGCTAACTGGTCAGGTGCAGCTAGCTGACCTAGG"
DESIGN = {"write_type": "insertion", "writer_family": "bridge_IS110", "site_seq": _PERM,
          "cargo_bp": 3000, "delivery_vehicle": "AAV_single", "max_offtarget_sites": 2}

# Fields a caller must still be able to read after serialisation for the result to be auditable.
CARRIED = ("provenance", "epistemic_status", "no_fabrication", "scope_flags", "unmapped_fields",
           "legal", "confidence", "interval")


def _client():
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from pen_stack.server.api import app
    assert fastapi
    return TestClient(app)


def test_rest_round_trip_carries_the_provenance_fields():
    r = _client().post("/verify", json=dict(DESIGN))
    assert r.status_code == 200
    payload = r.json()
    for field in CARRIED:
        assert field in payload, field
    assert payload["provenance"].get("rules_version")
    assert payload["no_fabrication"] is True


def test_rest_round_trip_reports_the_unenforced_constraint():
    payload = _client().post("/verify", json=dict(DESIGN)).json()
    assert payload["unmapped_fields"] == ["max_offtarget_sites"]
    assert any(f.get("kind") == "unmapped_constraint" for f in payload["scope_flags"])


def test_mcp_round_trip_matches_the_rest_payload():
    pytest.importorskip("fastmcp")
    from pen_stack.agent.mcp_server import verify_write
    direct = verify(dict(DESIGN)).model_dump()
    over_mcp = verify_write(dict(DESIGN))
    for field in CARRIED:
        assert over_mcp[field] == direct[field], field


def test_strict_mode_rejection_survives_the_rest_boundary(monkeypatch):
    monkeypatch.setenv("PEN_STACK_STRICT_FIELDS", "1")
    payload = _client().post("/verify", json=dict(DESIGN)).json()
    assert payload["legal"] is False
    assert [v["rule_id"] for v in payload["violations"]] == ["schema.unmapped_field"]


def test_immutability_does_not_cross_the_boundary():
    """The in-process type is frozen; the serialised payload is an ordinary mutable object.

    A caller that edits the JSON produces a document the platform never issued. Nothing in the payload
    prevents that, which is why the guarantee is scoped to the object model and not to the wire format.
    """
    from pydantic import ValidationError

    v = verify(dict(DESIGN))
    with pytest.raises(ValidationError):
        v.legal = True

    payload = v.model_dump()
    payload["legal"] = not v.legal
    assert payload["legal"] != v.legal


def test_a_caller_can_recheck_a_returned_payload():
    """Re-submitting the design reproduces the verdict, so a client can detect an altered payload."""
    first = verify(dict(DESIGN)).model_dump()
    tampered = dict(first)
    tampered["legal"] = not first["legal"]
    again = verify(dict(DESIGN)).model_dump()
    assert again["legal"] == first["legal"]
    assert again["legal"] != tampered["legal"]
    assert again["provenance"] == first["provenance"]

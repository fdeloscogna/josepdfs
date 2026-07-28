"""Offline tests for the generic engine — no REDCap, no LLM, no network.

Run either way (no third-party packages needed):
    python tests/test_engine.py
    pytest -q
They prove the schema-driven validation and record resolution actually work.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from josepdfs.domain import DomainConfig  # noqa: E402
from josepdfs.redcap import LiveRecords, build_row, to_iso
from josepdfs.testing import MockSchema

DOMAIN = DomainConfig(
    id_field="plant_id", fu_date_field="log_date",
    numeric_ranges={"height_cm": (0, 500)},
    persistent_fields=["watered"],
)


def _followup_target():
    return {"record_id": "42", "event": "followup_arm_1", "instance": 5,
            "patient_id": "PLANT-042"}


def test_to_iso_handles_two_and_four_digit_years():
    assert to_iso("14/05/2024") == "2024-05-14"
    assert to_iso("14-5-24") == "2024-05-14"
    assert to_iso("03/06/57") == "1957-06-03"


def test_build_row_keeps_valid_fields_and_sets_structure():
    candidate = {"_patient_id": "PLANT-042", "log_date": "14/05/2024",
                 "height_cm": "37", "health": "3", "watered": "1"}
    row, skipped = build_row(candidate, _followup_target(), MockSchema(), DOMAIN)
    assert row["height_cm"] == "37"
    assert row["health"] == "3"
    assert row["watered"] == "1"
    assert row["log_date"] == "2024-05-14"          # normalized to ISO
    assert row["record_id"] == "42"
    assert row["redcap_event_name"] == "followup_arm_1"
    assert row["redcap_repeat_instance"] == "5"
    assert "_patient_id" not in row                 # engine metadata, not a field


def test_build_row_drops_out_of_range_and_unknown_and_bad_code():
    candidate = {"height_cm": "9999",   # out of range
                 "not_a_field": "x",    # unknown field
                 "health": "9"}         # invalid coded value
    row, skipped = build_row(candidate, _followup_target(), MockSchema(), DOMAIN)
    assert "height_cm" not in row
    assert "not_a_field" not in row
    assert "health" not in row
    reasons = {f: why for f, _, why in skipped}
    assert "out of range" in reasons["height_cm"]
    assert reasons["not_a_field"] == "not a real field"
    assert "invalid coded" in reasons["health"]


def test_build_row_rejects_baseline_only_field_on_followup():
    # plant_id lives on the registration form (baseline event only)
    candidate = {"plant_id": "PLANT-042"}
    row, skipped = build_row(candidate, _followup_target(), MockSchema(), DOMAIN)
    assert "plant_id" not in row
    assert any(f == "plant_id" for f, _, _ in skipped)


def test_baseline_writes_identifier():
    candidate = {"_patient_id": "PLANT-042", "watered": "1"}
    target = {"record_id": "PLANT-042", "event": "baseline_arm_1",
              "instance": None, "patient_id": "PLANT-042"}
    row, _ = build_row(candidate, target, MockSchema(), DOMAIN)
    assert row["plant_id"] == "PLANT-042"
    assert row["redcap_event_name"] == "baseline_arm_1"


def _fake_live():
    live = LiveRecords.__new__(LiveRecords)   # bypass the API call in __init__
    live.d = DOMAIN
    live.id_to_record = {"PLANT-042": "42"}
    live.record_events = {"42": {"baseline_arm_1", "followup_arm_1"}}
    live.record_max_fu = {"42": 3}
    live.record_fu_dates = {"42": {"2024-05-14": 2}}
    return live


def test_resolve_existing_visit_is_an_update_not_a_duplicate():
    r = _fake_live().resolve("PLANT-042", "2024-05-14")
    assert r["update_existing_visit"] is True
    assert r["instance"] == 2 and r["new"] is False


def test_resolve_new_visit_gets_next_instance():
    r = _fake_live().resolve("PLANT-042", "2025-01-01")
    assert r["update_existing_visit"] is False
    assert r["instance"] == 4 and r["new"] is False


def test_resolve_unknown_patient_is_new_baseline():
    r = _fake_live().resolve("PLANT-999", "2025-01-01")
    assert r["new"] is True and r["event"] == "baseline_arm_1"
    assert r["autonumber"] is True                      # no prefix -> REDCap numbers


def test_number_parsing_does_not_bridge_across_separators():
    from josepdfs.numbers import clean_number, number_before
    # the classic bug: a preceding number must not glue in -> 1652, never 61652
    assert number_before("total 106. 1652 WIDGETS counted", r"WIDGETS\b") == 1652
    assert number_before("1821 WIDGETS", r"WIDGETS\b") == 1821
    assert clean_number("1.652") == 1652        # grouped-thousands (dot)
    assert clean_number("1 652") == 1652        # grouped-thousands (space)
    assert clean_number("1.5") == 1.5           # single dot, <3 digits -> decimal
    assert clean_number("41") == 41
    assert number_before("many WIDGETS", r"WIDGETS\b") is None   # no count -> None


def test_series_numbering_computes_next_in_prefix():
    d = DomainConfig(id_field="plant_id", fu_date_field="log_date",
                     record_id_prefix="SITE")
    live = LiveRecords.__new__(LiveRecords)
    live.d = d
    live.id_to_record = {}
    live.record_events = {}
    live.record_max_fu = {}
    live.record_fu_dates = {}
    live.series_max = {"SITE": 254}
    r = live.resolve("brand-new-patient", "2025-01-01")
    assert r["new"] is True
    assert r["record_id"] == "SITE-255"     # max+1 in the configured series
    assert r["autonumber"] is False         # explicit id, not REDCap auto-number


if __name__ == "__main__":
    # Run with plain Python (no pytest needed): `python tests/test_engine.py`
    import sys
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in fns:
        try:
            fn()
            passed += 1
            print(f"PASS {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)

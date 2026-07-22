#!/usr/bin/env python3
"""Offline demo — no REDCap, no LLM, no network.

Shows the heart of JosePDFs: candidate fields pulled from a document get
validated against a (mock) REDCap data dictionary and turned into a clean,
import-ready row, while impossible values are dropped with a reason.

    python demo_offline.py
"""
from josepdfs.domain import DomainConfig
from josepdfs.redcap import build_row
from josepdfs.testing import MockSchema

# Pretend a domain's extract_fields() read this out of a PDF care-log note.
# Note the two deliberately-bad values, to show validation working.
candidate = {
    "_patient_id": "PLANT-042",
    "_visit_date": "14/05/2024",
    "log_date": "14/05/2024",   # valid -> normalized to ISO
    "health": "3",              # valid coded value -> kept
    "watered": "1",             # valid -> kept
    "height_cm": "9999",        # real field but out of range -> dropped
    "plant_id": "PLANT-042",    # baseline-only field on a follow-up -> dropped
}

domain = DomainConfig(
    id_field="plant_id", fu_date_field="log_date",
    numeric_ranges={"height_cm": (0, 500)},
    persistent_fields=["watered"],
)
target = {"record_id": "42", "event": "followup_arm_1", "instance": 5,
          "patient_id": "PLANT-042"}

row, skipped = build_row(candidate, target, MockSchema(), domain)

print("INPUT (as if read from a PDF):")
for k, v in candidate.items():
    print(f"    {k} = {v}")
print("\nVALIDATED REDCAP ROW (ready to import):")
for k, v in row.items():
    print(f"    {k} = {v}")
print("\nDROPPED (with reason):")
for f, v, why in skipped:
    print(f"    {f} = {v}  ->  {why}")
print("\nThe engine wrote only fields that exist on this event and passed "
      "validation — nothing invalid can reach REDCap.")

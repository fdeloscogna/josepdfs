"""Orchestration: PDF -> domain extraction -> validated REDCap row(s).

The engine stays generic. It calls the domain to turn text into candidate
fields, resolves the record against live data, validates + builds the row,
carries forward ongoing state on a new follow-up, and (only if commit=True)
imports. Nothing is written unless you ask for it.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List

from . import ocr
from .domain import DomainConfig
from .redcap import LiveRecords, Schema, build_row, import_row, to_iso


def process(pdf_path: str, schema: Schema, live: LiveRecords,
            domain: DomainConfig, commit: bool = False) -> Dict[str, Any]:
    text = ocr.pdf_to_text(pdf_path)
    candidate = domain.extract_fields(text, schema, pdf_path=pdf_path) or {}
    patient_id = str(candidate.get("_patient_id", "")).strip()
    visit_iso = to_iso(str(candidate.get("_visit_date", "")).strip())

    target = live.resolve(patient_id, visit_iso)
    target["patient_id"] = patient_id

    row, skipped = build_row(candidate, target, schema, domain)
    row = domain.postprocess_row(row, target, schema)

    # Carry forward ongoing state on a NEW follow-up (not a new patient, not an
    # in-place update). The current document wins where it states a value; only
    # gaps are filled from the patient's most recent follow-up, and every
    # carried value is flagged.
    carried: List[str] = []
    if (target["event"] == domain.followup_event and not target["new"]
            and not target.get("update_existing_visit") and domain.persistent_fields):
        prior = live.latest_followup(target["record_id"])
        for f in domain.persistent_fields:
            if str(row.get(f, "")).strip() == "" and str(prior.get(f, "")).strip() != "":
                row[f] = str(prior[f])
                carried.append(f)
                cf = f"{schema.field_form.get(f, '')}_complete"
                if schema.is_real(cf):
                    row[cf] = "2"

    review_flags: List[str] = []
    if target["new"]:
        review_flags.append(
            "NEW record -> this creates a NEW BASELINE. Confirm it belongs in "
            "this project and the subject isn't already enrolled.")
    if carried:
        review_flags.append(
            "CARRIED FORWARD from the previous follow-up (not stated in this "
            f"document) - verify still current: {', '.join(carried)}.")

    report: Dict[str, Any] = {
        "file": os.path.basename(pdf_path),
        "patient_id": patient_id,
        "record_id": target["record_id"],
        "event": target["event"],
        "instance": target["instance"],
        "new_record": target["new"],
        "update_existing_visit": target.get("update_existing_visit", False),
        "force_autonumber": target.get("autonumber", target["new"]),
        "fields_written": row,
        "skipped": skipped,
        "carried_forward": carried,
        "review_flags": review_flags,
    }
    if commit:
        report["import_result"] = import_row(
            row, force_autonumber=target.get("autonumber", target["new"]))
    return report

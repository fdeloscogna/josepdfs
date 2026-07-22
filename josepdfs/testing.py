"""A tiny in-memory schema so the engine can be exercised offline — no REDCap
server, no network. Used by the test suite and the offline demo.

It mimics the fictional "plant care registry": a baseline form (plant_id) and a
repeating care-log follow-up (log_date, height_cm, health, watered).
"""
from __future__ import annotations

from typing import Any, Dict, Set


class MockSchema:
    def __init__(self):
        self.field_form: Dict[str, str] = {
            "plant_id": "registration", "log_date": "care_log",
            "height_cm": "care_log", "health": "care_log", "watered": "care_log",
            "registration_complete": "registration", "care_log_complete": "care_log",
        }
        self.field_type: Dict[str, str] = {
            "plant_id": "text", "log_date": "text", "height_cm": "text",
            "health": "radio", "watered": "yesno",
        }
        self.field_validation: Dict[str, str] = {"log_date": "date_dmy"}
        self.field_choices: Dict[str, Set[str]] = {
            "health": {"1", "2", "3"}, "watered": {"0", "1"},
        }
        self.field_choice_labels: Dict[str, Any] = {}
        self.form_events: Dict[str, Set[str]] = {
            "registration": {"baseline_arm_1"},
            "care_log": {"baseline_arm_1", "followup_arm_1"},
        }
        self.baseline_only: Set[str] = set()
        self.followup_only: Set[str] = set()

    def is_real(self, field: str) -> bool:
        return field in self.field_form

    def form_on_event(self, field: str, event: str) -> bool:
        form = self.field_form.get(field)
        return bool(form) and event in self.form_events.get(form, set())

    def allowed_on_event(self, field: str, event: str, baseline: str,
                         followup: str) -> bool:
        if event == followup and field in self.baseline_only:
            return False
        if event == baseline and field in self.followup_only:
            return False
        return True

    def valid_code(self, field: str, value: Any) -> bool:
        if field not in self.field_choices:
            return True
        return str(value) in self.field_choices[field]

    def resolve_choice(self, field: str, free_text: str):
        return None

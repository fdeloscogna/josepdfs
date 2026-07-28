"""Generic, dictionary-driven REDCap layer.

This module is field-agnostic: it downloads the project's data dictionary and
form-event mapping and validates every value it writes against the REAL schema
(field exists, is on the target event, its branching allows it there, coded
values are valid options). It resolves each record against LIVE data to decide
baseline-vs-follow-up and the next repeating instance, and it never invents a
field name — those come from the loaded `DomainConfig`.

Credentials come from the environment, never hard-coded:
    REDCAP_API_URL, REDCAP_TOKEN
"""
from __future__ import annotations

import io
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .domain import DomainConfig


def call(content: str, extra: Optional[Dict] = None):
    """POST to the REDCap API. Reads credentials at call time so a GUI can set
    them at runtime. `requests` is imported lazily so the offline engine (row
    validation, resolution, tests, demo) needs no third-party packages."""
    import requests  # lazy: only needed when actually talking to REDCap

    url = os.environ.get("REDCAP_API_URL", "")
    token = os.environ.get("REDCAP_TOKEN", "")
    if not url or not token:
        raise RuntimeError("Set REDCAP_API_URL and REDCAP_TOKEN in the environment.")
    payload = {"token": token, "content": content, "format": "json",
               "returnFormat": "json"}
    if extra:
        payload.update(extra)
    r = requests.post(url, data=payload, timeout=180)
    r.raise_for_status()
    return r


def to_iso(value: str) -> str:
    """Normalize dd/mm/yyyy or dd/mm/yy to ISO (yyyy-mm-dd). Two-digit years <=50
    become 20YY, otherwise 19YY (recent visits vs birth years)."""
    s = str(value).strip()
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{mo.zfill(2)}-{d.zfill(2)}"
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2})", s)
    if m:
        d, mo, yy = m.groups()
        year = f"20{yy}" if int(yy) <= 50 else f"19{yy}"
        return f"{year}-{mo.zfill(2)}-{d.zfill(2)}"
    return value


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #
class Schema:
    """Live data dictionary + form-event mapping, with event-restriction logic."""

    def __init__(self):
        meta = call("metadata").json()
        fem = call("formEventMapping", {"arms[0]": "1"}).json()

        self.field_form: Dict[str, str] = {}
        self.field_type: Dict[str, str] = {}
        self.field_validation: Dict[str, str] = {}
        self.field_choices: Dict[str, Set[str]] = {}
        self.field_choice_labels: Dict[str, List[Tuple[str, str]]] = {}
        self.field_branching: Dict[str, str] = {}
        self.checkbox_fields: Set[str] = set()

        for m in meta:
            f = m["field_name"]
            self.field_form[f] = m["form_name"]
            self.field_type[f] = m["field_type"]
            self.field_validation[f] = (
                m.get("text_validation_type_or_show_slider_number") or "")
            self.field_branching[f] = (m.get("branching_logic") or "").strip()
            if m["field_type"] in ("radio", "dropdown", "checkbox"):
                codes, labels = set(), []
                for part in m["select_choices_or_calculations"].split("|"):
                    part = part.strip()
                    if not part or "," not in part:
                        continue
                    code, label = part.split(",", 1)
                    codes.add(code.strip())
                    labels.append((code.strip(), label.strip().lower()))
                self.field_choices[f] = codes
                self.field_choice_labels[f] = labels
            elif m["field_type"] == "yesno":
                self.field_choices[f] = {"0", "1"}
            if m["field_type"] == "checkbox":
                self.checkbox_fields.add(f)

        self.form_events: Dict[str, Set[str]] = {}
        for m in fem:
            self.form_events.setdefault(m["form"], set()).add(m["unique_event_name"])

        self.baseline_only, self.followup_only = self._event_restricted_fields()

    def _event_restricted_fields(self) -> Tuple[Set[str], Set[str]]:
        ref = re.compile(r"\[([a-z0-9_]+)\]")
        eq = re.compile(r"\[event-name\]\s*=\s*'([a-z0-9_]+)'")
        ne = re.compile(r"\[event-name\]\s*<>\s*'([a-z0-9_]+)'")
        baseline_only: Set[str] = set()
        followup_only: Set[str] = set()
        for f, logic in self.field_branching.items():
            if not logic:
                continue
            eqs = set(eq.findall(logic))
            nes = set(ne.findall(logic))
            # a field pinned to exactly one event by equality (and not allowed on
            # the other by inequality) is restricted to that event
            for ev in eqs:
                if ev.startswith("baseline") and not any(
                        e.startswith("followup") for e in eqs):
                    baseline_only.add(f)
                if ev.startswith("followup") and not any(
                        e.startswith("baseline") for e in eqs):
                    followup_only.add(f)
        return baseline_only, followup_only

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

    def resolve_choice(self, field: str, free_text: str) -> Optional[int]:
        """Map free text to a coded option by matching the dictionary's labels."""
        labels = self.field_choice_labels.get(field)
        if not labels or not free_text:
            return None
        want = set(re.findall(r"[a-z0-9]+", free_text.lower()))
        best, best_score = None, 0.0
        for code, label in labels:
            toks = set(re.findall(r"[a-z0-9]+", label))
            if not toks:
                continue
            if free_text.lower() in label or label in free_text.lower():
                return int(code) if code.lstrip("-").isdigit() else None
            overlap = len(want & toks) / max(1, len(toks))
            if overlap > best_score:
                best, best_score = code, overlap
        if best is not None and best_score >= 0.5:
            return int(best) if best.lstrip("-").isdigit() else None
        return None


# --------------------------------------------------------------------------- #
# Live record resolution
# --------------------------------------------------------------------------- #
class LiveRecords:
    def __init__(self, domain: DomainConfig):
        self.d = domain
        rows = call("record", {
            "type": "flat",
            "fields[0]": "record_id",
            "fields[1]": domain.id_field,
            "fields[2]": domain.fu_date_field,
        }).json()
        self.id_to_record: Dict[str, str] = {}
        self.record_events: Dict[str, Set[str]] = {}
        self.record_max_fu: Dict[str, int] = {}
        self.record_fu_dates: Dict[str, Dict[str, int]] = {}
        # per-prefix highest record number, for group-prefixed auto-numbering
        # (e.g. "S1" -> 254 so the next new record is S1-255)
        self.series_max: Dict[str, int] = {}
        _series = re.compile(r"^(.*)-(\d+)$")
        _seen: Set[str] = set()
        for r in rows:
            rid = r.get("record_id", "")
            sid = (r.get(domain.id_field) or "").strip()
            ev = (r.get("redcap_event_name") or "").strip()
            if sid:
                self.id_to_record[sid] = rid
            self.record_events.setdefault(rid, set()).add(ev)
            if rid and rid not in _seen:
                _seen.add(rid)
                sm = _series.match(rid)
                if sm:
                    pfx, num = sm.group(1), int(sm.group(2))
                    self.series_max[pfx] = max(self.series_max.get(pfx, 0), num)
            if ev == domain.followup_event:
                inst = r.get("redcap_repeat_instance")
                if str(inst).strip().isdigit():
                    inst = int(inst)
                    self.record_max_fu[rid] = max(self.record_max_fu.get(rid, 0), inst)
                    d = (r.get(domain.fu_date_field) or "").strip()
                    if d:
                        self.record_fu_dates.setdefault(rid, {})[d] = inst

    def resolve(self, patient_id: str, visit_date_iso: str = "") -> Dict[str, Any]:
        d = self.d
        record_id = self.id_to_record.get(patient_id)
        if record_id and d.baseline_event in self.record_events.get(record_id, set()):
            existing = self.record_fu_dates.get(record_id, {}).get(visit_date_iso)
            if existing is not None:
                return {"record_id": record_id, "event": d.followup_event,
                        "instance": existing, "new": False,
                        "update_existing_visit": True}
            return {"record_id": record_id, "event": d.followup_event,
                    "instance": self.record_max_fu.get(record_id, 0) + 1,
                    "new": False, "update_existing_visit": False}
        # new patient: if a record-id prefix is configured (group-prefixed
        # auto-numbering), compute the next id in that series and set it
        # explicitly; otherwise fall back to REDCap auto-numbering.
        new = {"record_id": patient_id, "event": d.baseline_event,
               "instance": None, "new": True, "autonumber": True,
               "update_existing_visit": False}
        if d.record_id_prefix:
            nxt = self.series_max.get(d.record_id_prefix, 0) + 1
            self.series_max[d.record_id_prefix] = nxt   # reserve for this batch
            new.update(record_id=f"{d.record_id_prefix}-{nxt}", autonumber=False)
        return new

    def next_record_id(self, prefix: str) -> str:
        nxt = self.series_max.get(prefix, 0) + 1
        self.series_max[prefix] = nxt
        return f"{prefix}-{nxt}"

    def latest_followup(self, record_id: str) -> Dict[str, Any]:
        if not record_id:
            return {}
        try:
            rows = call("record", {"records[0]": record_id, "type": "flat"}).json()
        except Exception:  # noqa: BLE001
            return {}
        fus = [r for r in rows
               if r.get("redcap_event_name") == self.d.followup_event
               and (r.get(self.d.fu_date_field) or "").strip()]
        if not fus:
            return {}
        fus.sort(key=lambda r: r.get(self.d.fu_date_field, ""))
        return fus[-1]


# --------------------------------------------------------------------------- #
# Row building + import
# --------------------------------------------------------------------------- #
def build_row(candidate: Dict[str, Any], target: Dict, schema: Schema,
              domain: DomainConfig
              ) -> Tuple[Dict[str, str], List[Tuple[str, Any, str]]]:
    """Validate domain-extracted candidate fields against the live schema and
    return (redcap_row, skipped[(field, value, reason)])."""
    event = target["event"]
    row: Dict[str, str] = {}
    skipped: List[Tuple[str, Any, str]] = []
    forms_touched: Set[str] = set()

    for key, value in candidate.items():
        if key.startswith("_") or value in ("", None):
            continue  # keys like _patient_id / _visit_date are engine metadata
        field = domain.extractor_remap.get(key, key)
        if key in domain.extractor_drop or field in domain.extractor_drop:
            continue
        if field in domain.value_translate and value in domain.value_translate[field]:
            value = domain.value_translate[field][value]

        if isinstance(value, list):  # checkbox
            if not schema.is_real(field) or not schema.form_on_event(field, event):
                skipped.append((field, value, "not a checkbox on this event"))
                continue
            for code in schema.field_choices.get(field, set()):
                row[f"{field}___{code}"] = "0"
            forms_touched.add(schema.field_form[field])
            for code in value:
                if schema.valid_code(field, code):
                    row[f"{field}___{code}"] = "1"
                else:
                    skipped.append((f"{field}___{code}", code, "invalid checkbox code"))
            continue

        if not schema.is_real(field):
            skipped.append((field, value, "not a real field"))
            continue
        if not schema.form_on_event(field, event):
            skipped.append((field, value, f"form not on {event}"))
            continue
        if not schema.allowed_on_event(field, event, domain.baseline_event,
                                       domain.followup_event):
            skipped.append((field, value, "branching restricts to other event"))
            continue
        if schema.field_validation.get(field) == "date_dmy" or "date" in field:
            value = to_iso(value)
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
                skipped.append((field, value, "unparseable date"))
                continue
        if not schema.valid_code(field, value):
            skipped.append((field, value, "invalid coded value"))
            continue
        if field in domain.numeric_ranges:
            try:
                num = float(str(value).replace(",", "."))
            except ValueError:
                skipped.append((field, value, "non-numeric"))
                continue
            lo, hi = domain.numeric_ranges[field]
            if not (lo <= num <= hi):
                skipped.append((field, value, f"out of range [{lo},{hi}]"))
                continue
        row[field] = str(value)
        forms_touched.add(schema.field_form[field])

    # structural keys
    row["record_id"] = target["record_id"]
    row["redcap_event_name"] = event
    if event == domain.followup_event:
        row["redcap_repeat_instrument"] = ""
        row["redcap_repeat_instance"] = str(target["instance"])
    if event == domain.baseline_event and schema.is_real(domain.id_field):
        row[domain.id_field] = candidate.get("_patient_id", target["record_id"])
        forms_touched.add(schema.field_form[domain.id_field])

    for form in forms_touched:
        cf = f"{form}_complete"
        if schema.is_real(cf):
            row[cf] = "2"
    return row, skipped


def import_row(row: Dict[str, str], force_autonumber: bool) -> Dict:
    import csv as _csv
    buf = io.StringIO()
    writer = _csv.DictWriter(buf, fieldnames=list(row.keys()))
    writer.writeheader()
    writer.writerow(row)
    r = call("record", {
        "format": "csv", "type": "flat", "overwriteBehavior": "normal",
        "forceAutoNumber": "true" if force_autonumber else "false",
        "data": buf.getvalue(),
        "returnContent": "ids" if force_autonumber else "count",
    })
    try:
        return {"status": r.status_code, "body": r.json()}
    except Exception:  # noqa: BLE001
        return {"status": r.status_code, "body": r.text}

"""Example domain — a FICTIONAL "Plant Care Registry".

This ships with the public repo purely to demonstrate the DomainConfig
interface. It contains no real study, no medical content, and no one's CRF.
Copy this file to `domains_local/mine.py`, adapt it to your REDCap project, and
point `JOSEPDFS_DOMAIN=domains_local.mine` — your version stays gitignored.

The registry imagined here: each plant has a baseline record (species, pot size)
and repeating "care log" follow-ups (watering visits recording height and a
health rating). `watered` is treated as ongoing state that persists between
visits until changed.
"""
from __future__ import annotations

import re
from typing import Any, Dict

from josepdfs import llm
from josepdfs.domain import DomainConfig

_SYSTEM = (
    "You read short plant-care notes and output JSON. Keys: "
    "plant_id (string), log_date (dd/mm/yyyy), height_cm (number), "
    "health (1=poor,2=ok,3=good), watered (0/1). "
    "Include only keys you can read; reply with JSON only."
)


class PlantCareDomain(DomainConfig):
    def __init__(self):
        super().__init__(
            baseline_event="baseline_arm_1",
            followup_event="followup_arm_1",
            id_field="plant_id",
            fu_date_field="log_date",
            numeric_ranges={"height_cm": (0, 500)},
            persistent_fields=["watered"],
        )

    def extract_fields(self, text: str, schema: Any = None,
                       pdf_path: Any = None) -> Dict[str, Any]:
        data = llm.chat([{"role": "system", "content": _SYSTEM},
                         {"role": "user", "content": text[:4000]}])
        out: Dict[str, Any] = {}
        # engine metadata (identifier + visit date), prefixed with "_"
        if data.get("plant_id"):
            out["_patient_id"] = str(data["plant_id"]).strip()
        if data.get("log_date"):
            out["_visit_date"] = str(data["log_date"]).strip()
        # deterministic backstop for the date if the model missed it
        if "_visit_date" not in out:
            m = re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", text)
            if m:
                out["_visit_date"] = m.group(1)
        for f in ("log_date", "height_cm", "health", "watered", "plant_id"):
            if f in ("plant_id",):
                continue
            if data.get(f) not in (None, ""):
                out[f] = data[f]
        return out


def get_domain() -> DomainConfig:
    return PlantCareDomain()

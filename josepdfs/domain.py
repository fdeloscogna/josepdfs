"""Domain plugin interface.

JosePDFs's engine is completely generic: it knows how to OCR a PDF, talk to an
OpenAI-compatible LLM, and validate/import records against a live REDCap data
dictionary. It knows NOTHING about any particular study, disease, or set of
fields.

Everything project-specific — field names, prompts, extraction heuristics,
visit segmentation — lives in a `DomainConfig` subclass. Ship your real domain
as a *local, gitignored* module (see `domains_local/`) and point the
`JOSEPDFS_DOMAIN` environment variable at it. The public repo ships only the
fictional `domains.example` so the tool runs and documents itself without
exposing anyone's CRF.
"""
from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class DomainConfig:
    """Describe how one REDCap project maps to source documents.

    Subclass it, fill in the structural config + mapping hints, and implement
    `extract_fields`. Optionally implement `segment_visits` for longitudinal
    reconstruction.
    """

    # --- REDCap structural config -------------------------------------------
    baseline_event: str = "baseline_arm_1"
    followup_event: str = "followup_arm_1"
    id_field: str = "study_id"        # patient identifier field (on baseline)
    fu_date_field: str = "date_fu"    # date field of the repeating follow-up
    # Optional: if the project auto-numbers records within groups/centres with a
    # prefix (e.g. "S1" -> S1-1, S1-2, ...), set the prefix here and the engine
    # will compute the next id in that series (S1-(max+1)) and write it
    # explicitly. Leave None to let REDCap auto-number (forceAutoNumber).
    record_id_prefix: Optional[str] = None

    # --- validation / mapping hints (all optional) --------------------------
    # rename raw extractor keys to REDCap field names
    extractor_remap: Dict[str, str] = field(default_factory=dict)
    # raw keys to discard entirely
    extractor_drop: Set[str] = field(default_factory=set)
    # physiologic sanity ranges: field -> (low, high); values outside are dropped
    numeric_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    # value re-coding where the extractor's codes differ from REDCap's
    value_translate: Dict[str, Dict[Any, Any]] = field(default_factory=dict)
    # fields describing an ongoing state that persists across visits until
    # explicitly changed (carried forward on a new follow-up, then flagged)
    persistent_fields: List[str] = field(default_factory=list)

    # --- the domain's brains ------------------------------------------------
    def extract_fields(self, text: str, schema: Any = None,
                       pdf_path: Optional[str] = None) -> Dict[str, Any]:
        """Turn a document into candidate ``{redcap_field: value}``.

        This is where your OCR post-processing, LLM prompts, and deterministic
        detectors belong. You get the extracted ``text`` and, when available,
        the original ``pdf_path`` (some domains need the file itself to read
        tables or images). Return REDCap-coded values plus optional
        ``_patient_id`` / ``_visit_date`` metadata; the engine validates each
        field against the live data dictionary before writing anything.
        """
        raise NotImplementedError

    def postprocess_row(self, row: Dict[str, str], target: Dict[str, Any],
                        schema: Any) -> Dict[str, str]:
        """Optional: adjust the validated row before import (e.g. drop an exam
        whose date is far from the visit date). Default: no change."""
        return row

    def segment_visits(self, text: str, visit_date_iso: str
                       ) -> Optional[List[Dict[str, Any]]]:
        """Optional longitudinal hook.

        Split a full-history document into visit blocks so the engine can build
        a baseline + one follow-up per visit. Return a list of
        ``{"date": iso, "text": str, "current": bool}`` or ``None`` to disable
        (one record per document).
        """
        return None


def load_domain() -> DomainConfig:
    """Load the domain named by ``$JOSEPDFS_DOMAIN`` (default: the example).

    The module must expose ``get_domain() -> DomainConfig``.
    """
    name = os.environ.get("JOSEPDFS_DOMAIN", "domains.example")
    module = importlib.import_module(name)
    return module.get_domain()

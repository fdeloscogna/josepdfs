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
    def extract_fields(self, text: str, schema: Any = None) -> Dict[str, Any]:
        """Turn raw document text into candidate ``{redcap_field: value}``.

        This is where your OCR post-processing, LLM prompts, and deterministic
        detectors belong. Return REDCap-coded values; the engine validates each
        against the live data dictionary before writing anything.
        """
        raise NotImplementedError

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

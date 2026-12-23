"""Everything a reviewer may want to tune: model, thresholds and severities."""

from __future__ import annotations

import os

from .schemas import DocumentType, Severity

DEFAULT_MODEL = "gemini-3.8-flash"
API_ATTEMPTS = 4
API_TIMEOUT_MS = 120_000


def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL


# --- Documents ---------------------------------------------------------------
REQUIRED_DOCUMENTS = (
    DocumentType.PRIOR_AUTH_FORM,
    DocumentType.CLINICAL_NOTES,
    DocumentType.CT_REPORT,
    DocumentType.LAB_REPORT,
    DocumentType.PFT_REPORT,
)

# --- Rule thresholds (simplified for this exercise, not a coverage policy) ---
SUSPICIOUS_LUNG_RADS = frozenset({"4A", "4B", "4X"})
HIGH_MALIGNANCY_RISK_PERCENT = 65.0
MIN_FEV1_PERCENT = 30.0
REQUIRED_LAB_TESTS = ("INR", "PLATELETS")
CHECKED_LAB_TESTS = ("INR", "PT", "PTT", "PLATELETS")

# --- How far two documents may differ before the gap is a conflict -----------
NODULE_SIZE_TOLERANCE_MM = 3.0
SUV_TOLERANCE = 0.5
PERCENT_PREDICTED_TOLERANCE = 5.0

# --- CPT add-on code -> the primary code it must accompany -------------------
ADDITIONAL_LOBE_CODES = {"31632": "31628", "31633": "31629"}
NEEDLE_ASPIRATION_CODE = "31629"

# --- Severity of every finding -----------------------------------------------
# BLOCKING sends the case to MANUAL_REVIEW. WARNING is reported only.
SEVERITY = {
    "missing_document": Severity.BLOCKING,
    "patient_identity": Severity.BLOCKING,
    "nodule_location": Severity.BLOCKING,
    "nodule_size": Severity.BLOCKING,
    "lung_rads": Severity.BLOCKING,
    "clinical_value": Severity.BLOCKING,
    "procedure_mismatch": Severity.BLOCKING,
    "patient_age": Severity.WARNING,
    "discovery_history": Severity.WARNING,
    "cpt_coding": Severity.WARNING,
    "missing_cited_report": Severity.WARNING,
    "missing_signature": Severity.WARNING,
    "ambiguous_checkbox": Severity.WARNING,
    "pending_workup": Severity.WARNING,
    "unverified_quote": Severity.WARNING,
}

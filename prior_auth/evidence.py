"""Check that the quotes returned by the model really appear in the PDF text."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .config import SEVERITY
from .schemas import EvidenceField, Finding, LabName, SourceDocument

log = logging.getLogger(__name__)


def pdf_text(path: Path) -> str:
    """Text layer of the PDF. Empty for scanned files."""
    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    except (PyPdfError, OSError) as exc:
        log.warning("Could not read the text of %s: %s", path.name, exc)
        return ""


def check_all(documents: list[SourceDocument], pdf_folder: Path) -> list[Finding]:
    return [
        finding
        for document in documents
        for finding in check_quotes(document, pdf_text(pdf_folder / document.filename))
    ]


def check_quotes(document: SourceDocument, text: str) -> list[Finding]:
    """One warning per critical value without a quote that proves it."""
    quotes: dict[EvidenceField, list[str]] = {}
    for item in document.extraction.evidence:
        quotes.setdefault(item.field, []).append(item.quote)

    haystack = _squash(text)
    findings = []
    for field, values in _critical_values(document).items():
        problem = None
        if not haystack:
            problem = "the PDF has no readable text to check it against"
        elif field not in quotes:
            problem = "the model gave no supporting quote"
        elif not any(_supports(quote, values, haystack) for quote in quotes[field]):
            problem = "the supporting quote was not found in the PDF or lacks the value"
        if problem:
            shown = " x ".join(values)
            findings.append(
                Finding(
                    code="unverified_quote",
                    severity=SEVERITY["unverified_quote"],
                    message=f"{field.value} = {shown} could not be verified: {problem}.",
                    documents=[document.filename],
                )
            )
    return findings


def _critical_values(document: SourceDocument) -> dict[EvidenceField, list[str]]:
    data = document.extraction
    inr = next((lab.value for lab in data.labs if lab.test is LabName.INR), None)
    values = {
        EvidenceField.NODULE_SIZE: [f"{v:g}" for v in data.nodule.dimensions_mm],
        EvidenceField.LUNG_RADS: [data.lung_rads] if data.lung_rads else [],
        EvidenceField.SUV_MAX: _number(data.suv_max),
        EvidenceField.FEV1_PERCENT: _number(data.fev1_percent),
        EvidenceField.DLCO_PERCENT: _number(data.dlco_percent),
        EvidenceField.INR: _number(inr),
    }
    return {field: found for field, found in values.items() if found}


def _number(value: float | None) -> list[str]:
    return [] if value is None else [f"{value:g}"]


def _supports(quote: str, values: list[str], haystack: str) -> bool:
    squashed = _squash(quote)
    return bool(squashed) and squashed in haystack and all(_contains(quote, v) for v in values)


def _contains(quote: str, value: str) -> bool:
    try:
        number = float(value)
    except ValueError:
        return value.lower() in quote.lower()
    return any(float(found) == number for found in re.findall(r"\d+(?:\.\d+)?", quote))


def _squash(text: str) -> str:
    """Drop spacing and punctuation, which PDF tables and line breaks tend to change."""
    return re.sub(r"[^a-z0-9.%]", "", text.lower())

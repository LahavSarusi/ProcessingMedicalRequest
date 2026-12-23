"""Merge the per-document facts into one case and compare the documents with each other."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel, Field

from . import config, normalize
from .schemas import (
    BiopsyApproach,
    CodedItem,
    DocumentType,
    Finding,
    LabResult,
    Laterality,
    Lobe,
    RiskEstimate,
    SourceDocument,
)

FORM = DocumentType.PRIOR_AUTH_FORM
NOTES = DocumentType.CLINICAL_NOTES
CT = DocumentType.CT_REPORT
PET = DocumentType.PET_CT_REPORT
LABS = DocumentType.LAB_REPORT
PFT = DocumentType.PFT_REPORT


class Case(BaseModel):
    """The merged view of all documents. `sources` says which file each value came from."""

    case_id: str | None = None
    patient_name: str | None = None
    date_of_birth: str | None = None
    mrn: str | None = None

    provider_name: str | None = None
    provider_specialty: str | None = None
    provider_npi: str | None = None
    procedure: str | None = None
    approach: BiopsyApproach | None = None
    procedure_rationale: str | None = None
    cpt_codes: list[CodedItem] = Field(default_factory=list)
    diagnoses: list[CodedItem] = Field(default_factory=list)
    requested_date: str | None = None
    facility: str | None = None

    laterality: Laterality | None = None
    lobe: Lobe | None = None
    segment: str | None = None
    peripheral: bool = False
    nodule_dimensions_mm: list[float] = Field(default_factory=list)
    solid_component_mm: float | None = None
    nodule_characteristics: list[str] = Field(default_factory=list)
    described_as_suspicious: bool = False
    lung_rads: str | None = None
    suv_max: float | None = None
    malignancy_risks: list[RiskEstimate] = Field(default_factory=list)
    tissue_sampling_recommended_by: list[str] = Field(default_factory=list)

    copd: bool = False
    fev1_percent: float | None = None
    dlco_percent: float | None = None
    labs: list[LabResult] = Field(default_factory=list)
    contraindications: list[str] = Field(default_factory=list)

    sources: dict[str, str] = Field(default_factory=dict)

    @property
    def location(self) -> str | None:
        if self.laterality is None or self.lobe is None:
            return None
        return f"{self.laterality.value} {self.lobe.value} lobe"


def merge(documents: list[SourceDocument]) -> Case:
    """Take each value from its most authoritative document, then fall back to the others."""
    sources: dict[str, str] = {}

    def pick(field: str, get: Callable[[Any], Any], *priority: DocumentType) -> Any:
        ranked = sorted(
            documents,
            key=lambda doc: (
                priority.index(doc.extraction.document_type)
                if doc.extraction.document_type in priority
                else len(priority)
            ),
        )
        for doc in ranked:
            value = get(doc.extraction)
            if value is not None and value != [] and value != "":
                sources[field] = doc.filename
                return value
        return None

    risks = {
        risk.model.lower().split()[0] if risk.model.split() else risk.model: risk
        for doc in documents
        for risk in doc.extraction.malignancy_risks
    }

    return Case(
        case_id=pick("case_id", lambda d: d.request.tracking_number, FORM),
        patient_name=normalize.display_name(pick("patient_name", lambda d: d.patient.name, FORM)),
        date_of_birth=pick(
            "date_of_birth", lambda d: normalize.iso_date(d.patient.date_of_birth), FORM
        ),
        mrn=pick("mrn", lambda d: d.patient.mrn, NOTES),
        provider_name=pick("provider_name", lambda d: d.request.provider_name, FORM),
        provider_specialty=pick("provider_specialty", lambda d: d.request.provider_specialty, FORM),
        provider_npi=pick("provider_npi", lambda d: d.request.provider_npi, FORM),
        procedure=pick("procedure", lambda d: d.procedure.name, FORM, NOTES),
        approach=pick("approach", lambda d: d.procedure.approach, FORM, NOTES),
        procedure_rationale=pick(
            "procedure_rationale", lambda d: d.procedure.rationale, NOTES, FORM
        ),
        cpt_codes=pick("cpt_codes", lambda d: d.request.cpt_codes, FORM) or [],
        diagnoses=pick("diagnoses", lambda d: d.request.diagnoses, FORM) or [],
        requested_date=pick(
            "requested_date", lambda d: normalize.iso_date(d.request.requested_date), FORM
        ),
        facility=pick("facility", lambda d: d.request.facility, FORM),
        laterality=pick("laterality", lambda d: d.nodule.laterality, CT, NOTES, FORM),
        lobe=pick("lobe", lambda d: d.nodule.lobe, CT, NOTES, FORM),
        segment=pick("segment", lambda d: d.nodule.segment, CT, NOTES, FORM),
        peripheral=any(doc.extraction.nodule.peripheral for doc in documents),
        nodule_dimensions_mm=pick(
            "nodule_dimensions_mm", lambda d: d.nodule.dimensions_mm, CT, NOTES, FORM
        )
        or [],
        solid_component_mm=pick(
            "solid_component_mm", lambda d: d.nodule.solid_component_mm, CT, NOTES, FORM
        ),
        nodule_characteristics=pick(
            "nodule_characteristics", lambda d: d.nodule.characteristics, CT, NOTES, FORM
        )
        or [],
        described_as_suspicious=any(
            doc.extraction.nodule.described_as_suspicious for doc in documents
        ),
        lung_rads=pick(
            "lung_rads", lambda d: normalize.lung_rads_key(d.lung_rads), CT, NOTES, FORM
        ),
        suv_max=pick("suv_max", lambda d: d.suv_max, PET, NOTES, FORM),
        malignancy_risks=list(risks.values()),
        # The form is the request itself, so it cannot serve as its own recommendation.
        tissue_sampling_recommended_by=[
            doc.filename
            for doc in documents
            if doc.extraction.tissue_sampling_recommended
            and doc.extraction.document_type is not FORM
        ],
        copd=any(doc.extraction.copd for doc in documents),
        fev1_percent=pick("fev1_percent", lambda d: d.fev1_percent, PFT, NOTES, FORM),
        dlco_percent=pick("dlco_percent", lambda d: d.dlco_percent, PFT, NOTES, FORM),
        labs=pick("labs", lambda d: d.labs, LABS, NOTES) or [],
        contraindications=[
            f"{item} ({doc.filename})"
            for doc in documents
            for item in doc.extraction.contraindications
        ],
        sources=sources,
    )


def compare(documents: list[SourceDocument]) -> list[Finding]:
    """Every discrepancy or gap in the file, with its severity taken from the config."""
    findings: list[Finding] = []

    def add(code: str, message: str, files: Iterable[str] = ()) -> None:
        findings.append(
            Finding(
                code=code,
                severity=config.SEVERITY[code],
                message=message,
                documents=sorted(set(files)),
            )
        )

    _check_documents_present(documents, add)
    _check_identity(documents, add)
    _check_nodule(documents, add)
    _check_clinical_values(documents, add)
    _check_procedure(documents, add)
    _check_age(documents, add)
    _check_discovery(documents, add)
    _check_form(documents, add)
    _check_pending(documents, add)
    return findings


Add = Callable[..., None]


def _groups(documents: list[SourceDocument], get: Callable[[Any], Any]) -> dict[Any, list[str]]:
    """value -> files that state it. Documents that do not state it are skipped."""
    groups: dict[Any, list[str]] = defaultdict(list)
    for doc in documents:
        value = get(doc.extraction)
        if value is not None:
            groups[value].append(doc.filename)
    return groups


def _describe(groups: dict[Any, list[str]]) -> str:
    return "; ".join(
        f"{getattr(value, 'value', value)} in {', '.join(files)}" for value, files in groups.items()
    )


def _all_files(groups: dict[Any, list[str]]) -> list[str]:
    return [name for files in groups.values() for name in files]


def _check_documents_present(documents: list[SourceDocument], add: Add) -> None:
    present = {doc.extraction.document_type for doc in documents}
    for required in config.REQUIRED_DOCUMENTS:
        if required not in present:
            add("missing_document", f"Required document is missing: {required.value}.")

    # A study may be quoted by several documents although its own report was never supplied.
    cited: dict[DocumentType, list[str]] = defaultdict(list)
    for doc in documents:
        for study in doc.extraction.cited_studies:
            cited[study.type].append(doc.filename)
    for study_type, files in cited.items():
        skip = present | set(config.REQUIRED_DOCUMENTS) | {DocumentType.OTHER}
        if study_type not in skip:
            add(
                "missing_cited_report",
                f"Results of {study_type.value} are quoted, but the report itself is not in the "
                "case file, so they cannot be checked against the source.",
                files,
            )


def _check_identity(documents: list[SourceDocument], add: Add) -> None:
    checks = {
        "Patient name": lambda d: normalize.name_key(d.patient.name),
        "Date of birth": lambda d: normalize.iso_date(d.patient.date_of_birth),
        "MRN": lambda d: normalize.mrn_key(d.patient.mrn),
    }
    for label, get in checks.items():
        groups = _groups(documents, get)
        if len(groups) > 1:
            shown = {
                " ".join(value) if isinstance(value, tuple) else value: files
                for value, files in groups.items()
            }
            add("patient_identity", f"{label} differs: {_describe(shown)}.", _all_files(groups))


def _check_nodule(documents: list[SourceDocument], add: Add) -> None:
    for label, get in {
        "Nodule side": lambda d: d.nodule.laterality,
        "Nodule lobe": lambda d: d.nodule.lobe,
    }.items():
        groups = _groups(documents, get)
        if len(groups) > 1:
            add("nodule_location", f"{label} differs: {_describe(groups)}.", _all_files(groups))

    # Compare the largest dimension, so that '18 x 15 mm' agrees with '18mm'.
    _check_spread(
        documents,
        add,
        "nodule_size",
        "Nodule size (largest dimension, mm)",
        lambda d: max(d.nodule.dimensions_mm, default=None),
        config.NODULE_SIZE_TOLERANCE_MM,
    )

    groups = _groups(documents, lambda d: normalize.lung_rads_key(d.lung_rads))
    if len(groups) > 1:
        add("lung_rads", f"Lung-RADS differs: {_describe(groups)}.", _all_files(groups))


def _check_clinical_values(documents: list[SourceDocument], add: Add) -> None:
    percent = config.PERCENT_PREDICTED_TOLERANCE
    for label, get, tolerance in (
        ("SUVmax", lambda d: d.suv_max, config.SUV_TOLERANCE),
        ("FEV1 (% predicted)", lambda d: d.fev1_percent, percent),
        ("DLCO (% predicted)", lambda d: d.dlco_percent, percent),
    ):
        _check_spread(documents, add, "clinical_value", label, get, tolerance)


def _check_spread(
    documents: list[SourceDocument],
    add: Add,
    code: str,
    label: str,
    get: Callable[[Any], float | None],
    tolerance: float,
) -> None:
    groups = _groups(documents, get)
    if groups and max(groups) - min(groups) > tolerance:
        shown = {f"{value:g}": files for value, files in groups.items()}
        add(code, f"{label} differs: {_describe(shown)}.", _all_files(groups))


def _check_procedure(documents: list[SourceDocument], add: Add) -> None:
    groups = _groups(documents, lambda d: d.procedure.approach)
    if len(groups) > 1:
        add(
            "procedure_mismatch",
            f"Requested and recommended biopsy approach differ: {_describe(groups)}.",
            _all_files(groups),
        )


def _check_age(documents: list[SourceDocument], add: Add) -> None:
    for doc in documents:
        patient = doc.extraction.patient
        born = normalize.parse_date(patient.date_of_birth)
        written = normalize.parse_date(doc.extraction.document_date)
        if patient.stated_age is None or born is None or written is None:
            continue
        actual = normalize.age_on(born, written)
        if actual != patient.stated_age:
            add(
                "patient_age",
                f"Stated age is {patient.stated_age}, but the date of birth gives {actual} "
                f"on {written.isoformat()}.",
                [doc.filename],
            )


def _check_discovery(documents: list[SourceDocument], add: Add) -> None:
    groups = _groups(documents, lambda d: d.discovery_method)
    if len(groups) > 1:
        add(
            "discovery_history",
            f"The documents disagree on how the nodule was found: {_describe(groups)}.",
            _all_files(groups),
        )


def _check_form(documents: list[SourceDocument], add: Add) -> None:
    for doc in documents:
        if doc.extraction.document_type is not FORM:
            continue
        request = doc.extraction.request
        if request.signature_present is False:
            add("missing_signature", "The physician signature line is empty.", [doc.filename])
        for label, marked in (
            ("request type", request.request_types_marked),
            ("priority", request.priorities_marked),
        ):
            if len(marked) > 1:
                add(
                    "ambiguous_checkbox",
                    f"Cannot tell which {label} was selected: {', '.join(marked)} all look marked.",
                    [doc.filename],
                )
        _check_cpt(doc, add)


def _check_cpt(doc: SourceDocument, add: Add) -> None:
    """The case has one target nodule, so codes for a further lobe have nothing to refer to."""
    items = doc.extraction.request.cpt_codes
    codes = {item.code for item in items}
    for add_on, primary in config.ADDITIONAL_LOBE_CODES.items():
        if add_on not in codes:
            continue
        message = f"CPT {add_on} is for an additional lobe, but only one lobe is targeted."
        if primary not in codes:
            message += f" Its primary code, {primary}, is not on the request either."
        add("cpt_coding", message, [doc.filename])

    needle = next((i for i in items if i.code == config.NEEDLE_ASPIRATION_CODE), None)
    if needle and needle.description and "needle aspiration" not in needle.description.lower():
        add(
            "cpt_coding",
            f"CPT {needle.code} is a needle aspiration code, but the form describes it as "
            f"'{needle.description}'. A single-lobe transbronchial lung biopsy is 31628.",
            [doc.filename],
        )


def _check_pending(documents: list[SourceDocument], add: Add) -> None:
    for doc in documents:
        if doc.extraction.pending_workup:
            items = "; ".join(doc.extraction.pending_workup)
            add("pending_workup", f"Not yet completed: {items}.", [doc.filename])

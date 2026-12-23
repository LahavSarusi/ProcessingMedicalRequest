"""Data models: what Gemini returns per document, and what the program outputs."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    PRIOR_AUTH_FORM = "prior_auth_form"
    CLINICAL_NOTES = "clinical_notes"
    CT_REPORT = "ct_report"
    PET_CT_REPORT = "pet_ct_report"
    LAB_REPORT = "lab_report"
    PFT_REPORT = "pft_report"
    OTHER = "other"


class Laterality(str, Enum):
    RIGHT = "right"
    LEFT = "left"


class Lobe(str, Enum):
    UPPER = "upper"
    MIDDLE = "middle"
    LOWER = "lower"


class BiopsyApproach(str, Enum):
    TRANSBRONCHIAL = "transbronchial"
    TRANSTHORACIC = "transthoracic"
    SURGICAL = "surgical"
    OTHER = "other"


class DiscoveryMethod(str, Enum):
    CHEST_XRAY = "chest_xray"
    CT_SCREENING = "ct_screening"
    OTHER = "other"


class LabName(str, Enum):
    INR = "INR"
    PT = "PT"
    PTT = "PTT"
    PLATELETS = "PLATELETS"


class EvidenceField(str, Enum):
    NODULE_SIZE = "nodule_size"
    LUNG_RADS = "lung_rads"
    SUV_MAX = "suv_max"
    FEV1_PERCENT = "fev1_percent"
    DLCO_PERCENT = "dlco_percent"
    INR = "inr"


# --- Extraction (one object per document) ------------------------------------


class Patient(BaseModel):
    name: str | None = Field(None, description="Patient name exactly as printed.")
    date_of_birth: str | None = Field(None, description="YYYY-MM-DD.")
    mrn: str | None = Field(
        None, description="Medical record number (MRN) only. Never use the Medicare ID."
    )
    stated_age: int | None = Field(
        None, description="Age as written in the document. Do not calculate it."
    )


class CodedItem(BaseModel):
    code: str
    description: str | None = Field(None, description="Description as printed.")


class Request(BaseModel):
    """Administrative request details. Filled from the authorization form only."""

    tracking_number: str | None = None
    provider_name: str | None = None
    provider_specialty: str | None = None
    provider_npi: str | None = None
    cpt_codes: list[CodedItem] = Field(default_factory=list)
    diagnoses: list[CodedItem] = Field(default_factory=list)
    requested_date: str | None = Field(None, description="Requested service date, YYYY-MM-DD.")
    facility: str | None = Field(None, description="Where the procedure will take place.")
    signature_present: bool | None = Field(
        None,
        description=(
            "Is the physician signature line filled in? A printed name under an "
            "empty line is not a signature."
        ),
    )
    request_types_marked: list[str] = Field(
        default_factory=list, description="Every 'Request Type' option whose box is marked."
    )
    priorities_marked: list[str] = Field(
        default_factory=list, description="Every 'Priority' option whose box is marked."
    )


class Procedure(BaseModel):
    """The biopsy requested by the form, or recommended by the clinical notes."""

    name: str | None = Field(None, description="Procedure name as printed.")
    approach: BiopsyApproach | None = None
    rationale: str | None = Field(
        None, description="One or two sentences: why this procedure was chosen over others."
    )


class Nodule(BaseModel):
    """The main nodule under evaluation. Ignore small secondary nodules."""

    laterality: Laterality | None = None
    lobe: Lobe | None = None
    segment: str | None = None
    peripheral: bool | None = Field(None, description="True only if described as peripheral.")
    dimensions_mm: list[float] = Field(
        default_factory=list, description="Overall size in mm, e.g. '18 x 15 mm' -> [18, 15]."
    )
    solid_component_mm: float | None = None
    characteristics: list[str] = Field(
        default_factory=list, description="Short terms, e.g. 'part-solid', 'spiculated margins'."
    )
    described_as_suspicious: bool | None = Field(
        None, description="True if the document calls it suspicious or concerning for malignancy."
    )


class RiskEstimate(BaseModel):
    model: str = Field(description="Risk model name, e.g. 'Brock'.")
    percent: float


class LabResult(BaseModel):
    test: LabName
    value: float
    unit: str | None = None
    reference_low: float | None = None
    reference_high: float | None = None


class CitedStudy(BaseModel):
    type: DocumentType
    date: str | None = Field(None, description="YYYY-MM-DD.")


class Evidence(BaseModel):
    field: EvidenceField
    quote: str = Field(description="Short verbatim quote that contains the value.")


class DocumentExtraction(BaseModel):
    """Facts stated in a single medical document. Anything not stated stays null or empty."""

    document_type: DocumentType
    document_date: str | None = Field(
        None, description="Visit, exam, collection or submission date, YYYY-MM-DD."
    )
    patient: Patient = Field(default_factory=Patient)
    request: Request = Field(default_factory=Request)
    procedure: Procedure = Field(default_factory=Procedure)
    nodule: Nodule = Field(default_factory=Nodule)
    discovery_method: DiscoveryMethod | None = Field(
        None, description="The first test that revealed the nodule, according to this document."
    )
    lung_rads: str | None = Field(None, description="Category only, e.g. '4B'.")
    suv_max: float | None = None
    malignancy_risks: list[RiskEstimate] = Field(default_factory=list)
    tissue_sampling_recommended: bool | None = Field(
        None, description="True if a clinician recommends biopsy or tissue sampling."
    )
    copd: bool | None = Field(None, description="True if the document states the patient has COPD.")
    fev1_percent: float | None = Field(None, description="Pre-bronchodilator FEV1, % predicted.")
    dlco_percent: float | None = Field(None, description="DLCO, % predicted (not DLCO/VA).")
    labs: list[LabResult] = Field(
        default_factory=list, description="INR, PT, PTT and platelets, only with numeric results."
    )
    contraindications: list[str] = Field(
        default_factory=list,
        description=(
            "Only explicit statements that this patient should not undergo bronchoscopy, biopsy "
            "or anesthesia. Not general risks, and not reasons against alternative procedures."
        ),
    )
    pending_workup: list[str] = Field(
        default_factory=list, description="Pre-procedure tests or evaluations not yet completed."
    )
    cited_studies: list[CitedStudy] = Field(
        default_factory=list, description="Other studies whose results this document cites."
    )
    evidence: list[Evidence] = Field(
        default_factory=list, description="One quote per evidence field that has a value here."
    )


class SourceDocument(BaseModel):
    """An extraction together with the file it came from."""

    filename: str
    extraction: DocumentExtraction


# --- Review results ----------------------------------------------------------


class Severity(str, Enum):
    BLOCKING = "BLOCKING"
    WARNING = "WARNING"


class Finding(BaseModel):
    code: str
    severity: Severity
    message: str
    documents: list[str] = Field(default_factory=list)


class RuleResult(BaseModel):
    rule: str
    passed: bool
    explanation: str


class Status(str, Enum):
    APPROVE = "APPROVE"
    MANUAL_REVIEW = "MANUAL_REVIEW"


# --- output.json (exactly the structure required by the assignment) ----------


class OutputPatient(BaseModel):
    name: str | None
    date_of_birth: str | None
    mrn: str | None


class OutputRequest(BaseModel):
    procedure: str | None
    cpt_codes: list[str]
    requested_date: str | None


class ClinicalSummary(BaseModel):
    finding: str | None
    nodule_size: str | None
    lung_rads: str | None
    suv_max: int | float | None
    fev1_percent: int | float | None
    dlco_percent: int | float | None
    coagulation_status: str


class Recommendation(BaseModel):
    status: Status
    reason: str


class Output(BaseModel):
    case_id: str | None
    patient: OutputPatient
    request: OutputRequest
    clinical_summary: ClinicalSummary
    recommendation: Recommendation

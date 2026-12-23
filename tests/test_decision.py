"""The supplied case is approved, and breaking any relevant fact sends it to review."""

import pytest

from prior_auth.pipeline import build_output, review
from prior_auth.schemas import BiopsyApproach, DocumentType, LabName, Laterality, Lobe, Severity

FORM = DocumentType.PRIOR_AUTH_FORM
NOTES = DocumentType.CLINICAL_NOTES
CT = DocumentType.CT_REPORT
LABS = DocumentType.LAB_REPORT
PFT = DocumentType.PFT_REPORT

# Copied from the assignment. The reason is free text there, so it is checked separately.
EXPECTED = {
    "case_id": "PA-2025-847291",
    "patient": {"name": "Margaret A. Johnson", "date_of_birth": "1952-03-15", "mrn": "847291"},
    "request": {
        "procedure": "Robotic-Assisted Transbronchial Lung Biopsy",
        "cpt_codes": ["31629", "31632", "77012"],
        "requested_date": "2025-12-10",
    },
    "clinical_summary": {
        "finding": "Suspicious right upper lobe pulmonary nodule",
        "nodule_size": "18 x 15 mm",
        "lung_rads": "4B",
        "suv_max": 4.2,
        "fev1_percent": 62,
        "dlco_percent": 58,
        "coagulation_status": "Normal",
    },
    "recommendation": {"status": "APPROVE"},
}


def test_supplied_case_matches_the_assignment(documents):
    output = build_output(review(documents)).model_dump(mode="json")
    reason = output["recommendation"].pop("reason")
    assert output == EXPECTED
    assert "right upper lobe" in reason and "COPD" in reason


def test_known_discrepancies_are_reported_as_warnings(documents):
    findings = review(documents).findings
    assert {f.severity for f in findings} == {Severity.WARNING}
    assert {f.code for f in findings} == {
        "patient_age",
        "discovery_history",
        "cpt_coding",
        "missing_cited_report",
        "missing_signature",
        "ambiguous_checkbox",
        "pending_workup",
    }


def set_lab(case, name, value):
    next(lab for lab in case.get(LABS).labs if lab.test is name).value = value


def no_recommendation(case):
    for doc in case:
        if doc.extraction.document_type is not FORM:
            doc.extraction.tissue_sampling_recommended = None


def not_suspicious(case):
    for doc in case:
        if doc.extraction.lung_rads:
            doc.extraction.lung_rads = "2"
        doc.extraction.malignancy_risks = []


def no_rationale(case):
    for doc in case:
        doc.extraction.procedure.rationale = None


def no_mrn(case):
    for doc in case:
        doc.extraction.patient.mrn = None


BROKEN_CASES = {
    "missing lab report": (lambda c: c.drop(LABS), "missing_document"),
    "missing CT report": (lambda c: c.drop(CT), "missing_document"),
    "different MRN": (lambda c: setattr(c.get(LABS).patient, "mrn", "111111"), "patient_identity"),
    "different name": (
        lambda c: setattr(c.get(CT).patient, "name", "SMITH, JOHN"),
        "patient_identity",
    ),
    "different birth date": (
        lambda c: setattr(c.get(PFT).patient, "date_of_birth", "1960-01-01"),
        "patient_identity",
    ),
    "nodule on the left": (
        lambda c: setattr(c.get(NOTES).nodule, "laterality", Laterality.LEFT),
        "nodule_location",
    ),
    "nodule in another lobe": (
        lambda c: setattr(c.get(CT).nodule, "lobe", Lobe.LOWER),
        "nodule_location",
    ),
    "different nodule size": (
        lambda c: setattr(c.get(FORM).nodule, "dimensions_mm", [8]),
        "nodule_size",
    ),
    "different Lung-RADS": (lambda c: setattr(c.get(CT), "lung_rads", "3"), "lung_rads"),
    "different FEV1": (lambda c: setattr(c.get(PFT), "fev1_percent", 40), "clinical_value"),
    "another biopsy recommended": (
        lambda c: setattr(c.get(NOTES).procedure, "approach", BiopsyApproach.TRANSTHORACIC),
        "procedure_mismatch",
    ),
    "high INR": (lambda c: set_lab(c, LabName.INR, 2.4), "no_clear_contraindication"),
    "low platelets": (lambda c: set_lab(c, LabName.PLATELETS, 40), "no_clear_contraindication"),
    "INR not reported": (
        lambda c: c.get(LABS).labs.pop(0),
        "no_clear_contraindication",
    ),
    "stated contraindication": (
        lambda c: c.get(NOTES).contraindications.append("Unstable angina"),
        "no_clear_contraindication",
    ),
    "no tissue sampling recommendation": (no_recommendation, "tissue_sampling_recommended"),
    "nodule not suspicious": (not_suspicious, "suspicious_nodule"),
    "no rationale": (no_rationale, "procedure_fits_patient"),
    "no MRN anywhere": (no_mrn, "required_information"),
}


@pytest.mark.parametrize("name", BROKEN_CASES)
def test_broken_case_goes_to_manual_review(documents, name):
    break_case, expected_cause = BROKEN_CASES[name]
    break_case(documents)
    result = review(documents)

    causes = {f.code for f in result.findings if f.severity is Severity.BLOCKING}
    causes |= {rule.rule for rule in result.rules if not rule.passed}
    assert result.recommendation.status.value == "MANUAL_REVIEW"
    assert expected_cause in causes
    build_output(result)  # an incomplete case must still produce a valid output


def test_no_documents_at_all_is_manual_review():
    result = review([])
    assert result.recommendation.status.value == "MANUAL_REVIEW"
    build_output(result)

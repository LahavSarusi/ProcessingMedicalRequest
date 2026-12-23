"""Connect the stages and build the two result files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from . import consistency, normalize, rules
from .consistency import Case
from .schemas import (
    ClinicalSummary,
    Finding,
    Output,
    OutputPatient,
    OutputRequest,
    Recommendation,
    RuleResult,
    Severity,
    SourceDocument,
)


class Review(BaseModel):
    case: Case
    rules: list[RuleResult]
    findings: list[Finding]
    recommendation: Recommendation


def review(documents: list[SourceDocument], extra_findings: list[Finding] | None = None) -> Review:
    case = consistency.merge(documents)
    findings = consistency.compare(documents) + (extra_findings or [])
    results = rules.evaluate(case)
    return Review(
        case=case,
        rules=results,
        findings=findings,
        recommendation=rules.decide(case, results, findings),
    )


def build_output(result: Review) -> Output:
    case = result.case
    finding = None
    if case.location:
        suspicious = next(r.passed for r in result.rules if r.rule == "suspicious_nodule")
        finding = f"{case.location} pulmonary nodule"
        finding = f"Suspicious {finding}" if suspicious else finding.capitalize()
    return Output(
        case_id=case.case_id,
        patient=OutputPatient(
            name=case.patient_name, date_of_birth=case.date_of_birth, mrn=case.mrn
        ),
        request=OutputRequest(
            procedure=case.procedure,
            cpt_codes=[item.code for item in case.cpt_codes],
            requested_date=case.requested_date,
        ),
        clinical_summary=ClinicalSummary(
            finding=finding,
            nodule_size=normalize.format_size(case.nodule_dimensions_mm),
            lung_rads=case.lung_rads,
            suv_max=normalize.compact_number(case.suv_max),
            fev1_percent=normalize.compact_number(case.fev1_percent),
            dlco_percent=normalize.compact_number(case.dlco_percent),
            coagulation_status=rules.coagulation_status(case.labs),
        ),
        recommendation=result.recommendation,
    )


def build_details(
    result: Review, documents: list[SourceDocument], extraction_source: str
) -> dict[str, Any]:
    def by_severity(severity: Severity) -> list[dict[str, Any]]:
        return [
            f.model_dump(mode="json", exclude={"severity"})
            for f in result.findings
            if f.severity is severity
        ]

    return {
        "extraction_source": extraction_source,
        "recommendation": result.recommendation.model_dump(mode="json"),
        "rules": [rule.model_dump(mode="json") for rule in result.rules],
        "blocking_findings": by_severity(Severity.BLOCKING),
        "warnings": by_severity(Severity.WARNING),
        "case": result.case.model_dump(mode="json"),
        "evidence": {
            doc.filename: [item.model_dump(mode="json") for item in doc.extraction.evidence]
            for doc in documents
        },
    }

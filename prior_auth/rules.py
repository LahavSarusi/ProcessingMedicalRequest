"""The decision. Deterministic: the same facts always give the same recommendation."""

from __future__ import annotations

from . import config, normalize
from .consistency import Case
from .schemas import (
    BiopsyApproach,
    Finding,
    LabResult,
    Recommendation,
    RuleResult,
    Severity,
    Status,
)


def coagulation_status(labs: list[LabResult]) -> str:
    """'Normal', 'Abnormal' or 'Unknown', judged by the laboratory's own reference ranges."""
    results = {lab.test.value: lab for lab in labs if lab.test.value in config.CHECKED_LAB_TESTS}
    if any(_out_of_range(lab) for lab in results.values()):
        return "Abnormal"
    for name in config.REQUIRED_LAB_TESTS:
        lab = results.get(name)
        if lab is None or (lab.reference_low is None and lab.reference_high is None):
            return "Unknown"
    return "Normal"


def _out_of_range(lab: LabResult) -> bool:
    too_low = lab.reference_low is not None and lab.value < lab.reference_low
    too_high = lab.reference_high is not None and lab.value > lab.reference_high
    return too_low or too_high


def evaluate(case: Case) -> list[RuleResult]:
    return [
        _required_information(case),
        _suspicious_nodule(case),
        _tissue_sampling_recommended(case),
        _procedure_fits(case),
        _no_contraindication(case),
    ]


def decide(case: Case, rules: list[RuleResult], findings: list[Finding]) -> Recommendation:
    blockers = [f.message for f in findings if f.severity is Severity.BLOCKING]
    failures = [r.explanation for r in rules if not r.passed]
    if blockers or failures:
        reason = "The case needs manual review. " + " ".join(blockers + failures)
        return Recommendation(status=Status.MANUAL_REVIEW, reason=reason)
    return Recommendation(status=Status.APPROVE, reason=_approval_reason(case))


def _required_information(case: Case) -> RuleResult:
    required = {
        "case ID": case.case_id,
        "patient name": case.patient_name,
        "date of birth": case.date_of_birth,
        "MRN": case.mrn,
        "requested procedure": case.procedure,
        "CPT codes": case.cpt_codes,
        "requested date": case.requested_date,
        "nodule location": case.location,
        "nodule size": case.nodule_dimensions_mm,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        return _result("required_information", False, f"Missing data: {', '.join(missing)}.")
    return _result("required_information", True, "All required case details were found.")


def _suspicious_nodule(case: Case) -> RuleResult:
    signs = []
    if case.lung_rads in config.SUSPICIOUS_LUNG_RADS:
        signs.append(f"Lung-RADS {case.lung_rads}")
    signs += [
        f"{risk.model} malignancy risk {risk.percent:g}%"
        for risk in case.malignancy_risks
        if risk.percent >= config.HIGH_MALIGNANCY_RISK_PERCENT
    ]
    if not signs:
        return _result(
            "suspicious_nodule",
            False,
            "No Lung-RADS category or risk estimate shows a suspicious nodule.",
        )
    return _result("suspicious_nodule", True, f"Suspicious nodule: {', '.join(signs)}.")


def _tissue_sampling_recommended(case: Case) -> RuleResult:
    files = case.tissue_sampling_recommended_by
    if not files:
        return _result(
            "tissue_sampling_recommended",
            False,
            "No clinical document recommends tissue sampling.",
        )
    return _result(
        "tissue_sampling_recommended", True, f"Tissue sampling recommended in {', '.join(files)}."
    )


def _procedure_fits(case: Case) -> RuleResult:
    name = "procedure_fits_patient"
    if case.approach is not BiopsyApproach.TRANSBRONCHIAL:
        return _result(name, False, "The request is not clearly a transbronchial biopsy.")
    if not case.procedure_rationale:
        return _result(name, False, "No reason is documented for choosing this procedure.")
    support = _procedure_support(case)
    if not support:
        return _result(
            name, False, "Neither the nodule location nor lung disease explains the approach."
        )
    return _result(name, True, f"The transbronchial approach fits {' and '.join(support)}.")


def _procedure_support(case: Case) -> list[str]:
    support = []
    if case.peripheral:
        support.append("the peripheral nodule location")
    if case.copd:
        support.append("the patient's COPD")
    return support


def _no_contraindication(case: Case) -> RuleResult:
    problems = [f"Documented contraindication: {item}." for item in case.contraindications]

    coagulation = coagulation_status(case.labs)
    if coagulation == "Abnormal":
        bad = [f"{lab.test.value} {lab.value:g}" for lab in case.labs if _out_of_range(lab)]
        problems.append(f"Coagulation results outside the reference range: {', '.join(bad)}.")
    elif coagulation == "Unknown":
        problems.append("INR or platelet results with a reference range are missing.")

    if case.fev1_percent is None or case.dlco_percent is None:
        problems.append("FEV1 or DLCO is missing.")
    elif case.fev1_percent < config.MIN_FEV1_PERCENT:
        problems.append(f"FEV1 is very low ({case.fev1_percent:g}% predicted).")

    if problems:
        return _result("no_clear_contraindication", False, " ".join(problems))
    return _result(
        "no_clear_contraindication",
        True,
        f"Coagulation is normal, FEV1 is {case.fev1_percent:g}% and DLCO is "
        f"{case.dlco_percent:g}% predicted.",
    )


def _approval_reason(case: Case) -> str:
    details = [normalize.format_size(case.nodule_dimensions_mm)]
    if case.lung_rads:
        details.append(f"Lung-RADS {case.lung_rads}")
    if case.suv_max is not None:
        details.append(f"SUVmax {case.suv_max:g}")
    return (
        f"The clinical findings support tissue diagnosis of a suspicious {case.location} "
        f"pulmonary nodule ({', '.join(d for d in details if d)}). The requested procedure is "
        f"appropriate given {' and '.join(_procedure_support(case))}. Coagulation and pulmonary "
        "function results show no clear contraindication."
    )


def _result(rule: str, passed: bool, explanation: str) -> RuleResult:
    return RuleResult(rule=rule, passed=passed, explanation=explanation)

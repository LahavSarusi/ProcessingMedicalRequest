from datetime import date

import pytest

from prior_auth import normalize
from prior_auth.evidence import check_quotes, pdf_text
from prior_auth.schemas import DocumentType, EvidenceField


def test_names_and_dates_are_normalized():
    assert normalize.display_name("JOHNSON, MARGARET A.") == "Margaret A. Johnson"
    assert normalize.name_key("JOHNSON, MARGARET A.") == normalize.name_key("Margaret Johnson")
    for text in ("2025-12-10", "12/10/2025", "December 10, 2025"):
        assert normalize.iso_date(text) == "2025-12-10"
    assert normalize.iso_date("soon") is None
    assert normalize.age_on(date(1952, 3, 15), date(2025, 3, 14)) == 72


@pytest.mark.parametrize("text", ["4B", "Category 4B", "Lung-RADS 4b"])
def test_lung_rads_is_normalized(text):
    assert normalize.lung_rads_key(text) == "4B"


def test_every_saved_quote_exists_in_the_pdf(documents, pdf_folder):
    for doc in documents:
        assert check_quotes(doc, pdf_text(pdf_folder / doc.filename)) == []


def _ct(documents):
    return next(d for d in documents if d.extraction.document_type is DocumentType.CT_REPORT)


def test_invented_quote_is_reported(documents, pdf_folder):
    ct = _ct(documents)
    lung_rads = next(e for e in ct.extraction.evidence if e.field is EvidenceField.LUNG_RADS)
    lung_rads.quote = "Lung-RADS category is clearly 4B"
    findings = check_quotes(ct, pdf_text(pdf_folder / ct.filename))
    assert [f.code for f in findings] == ["unverified_quote"]


def test_quote_must_contain_the_value(documents, pdf_folder):
    ct = _ct(documents)
    ct.extraction.nodule.dimensions_mm = [28, 15]  # the quote is real, the value is not
    assert len(check_quotes(ct, pdf_text(pdf_folder / ct.filename))) == 1


def test_scanned_pdf_is_reported_as_unverifiable(documents):
    findings = check_quotes(_ct(documents), text="")
    assert findings and all("no readable text" in f.message for f in findings)

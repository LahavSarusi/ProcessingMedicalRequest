import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from prior_auth.schemas import DocumentType, SourceDocument  # noqa: E402

EXTRACTIONS = ROOT / "tests" / "fixtures" / "extractions"


class CaseFile(list):
    """The case documents, with quick access by type so a test can break one of them."""

    def get(self, kind: DocumentType):
        return next(doc.extraction for doc in self if doc.extraction.document_type is kind)

    def drop(self, kind: DocumentType) -> None:
        self[:] = [doc for doc in self if doc.extraction.document_type is not kind]


@pytest.fixture
def documents() -> CaseFile:
    return CaseFile(
        SourceDocument.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(EXTRACTIONS.glob("*.json"))
    )


@pytest.fixture
def pdf_folder() -> Path:
    return ROOT / "documents"

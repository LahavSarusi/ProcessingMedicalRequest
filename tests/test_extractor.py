"""The Gemini client is replaced by a stub, so these tests need no key or network."""

from types import SimpleNamespace

import pytest
from google.genai import errors

from prior_auth.extractor import ExtractionError, GeminiExtractor

VALID = '{"document_type": "ct_report", "lung_rads": "4B"}'


class StubClient:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []
        self.models = self

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply)


@pytest.fixture
def pdf(pdf_folder):
    return pdf_folder / "03_CT_Chest_Report.pdf"


def test_reply_becomes_an_extraction(pdf):
    client = StubClient(VALID)
    document = GeminiExtractor("key", "some-model", client).extract(pdf)
    assert document.filename == pdf.name
    assert document.extraction.lung_rads == "4B"
    assert client.calls[0]["model"] == "some-model"
    assert client.calls[0]["contents"][0].inline_data.mime_type == "application/pdf"


def test_malformed_reply_is_requested_again(pdf):
    client = StubClient("not json", VALID)
    assert GeminiExtractor("key", "m", client).extract(pdf).extraction.lung_rads == "4B"


@pytest.mark.parametrize(
    "replies",
    [
        ("", None),
        (errors.ClientError(400, {"error": {"message": "API key not valid"}}),),
        (ConnectionError("offline"),),
    ],
)
def test_failure_raises_instead_of_guessing(pdf, replies):
    with pytest.raises(ExtractionError):
        GeminiExtractor("key", "m", StubClient(*replies)).extract(pdf)

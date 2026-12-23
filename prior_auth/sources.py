"""Two ways to get the extracted documents: from Gemini, or from saved JSON files.

Both return the documents and a label that says where they came from.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import config, storage
from .extractor import ExtractionError, GeminiExtractor
from .schemas import SourceDocument


def extract_live(pdfs: list[Path], output: Path) -> tuple[list[SourceDocument], str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ExtractionError("GEMINI_API_KEY is not set. Copy .env.example to .env and add it.")
    model = config.gemini_model()
    extractor = GeminiExtractor(api_key, model)
    documents = [extractor.extract(pdf) for pdf in pdfs]
    storage.save_extractions(output, documents)
    return documents, f"gemini:{model}"


def load_saved(folder: Path) -> tuple[list[SourceDocument], str]:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ExtractionError(f"No JSON files in {folder}")
    documents = [
        SourceDocument.model_validate_json(path.read_text(encoding="utf-8")) for path in files
    ]
    return documents, f"replay:{folder.as_posix()}"

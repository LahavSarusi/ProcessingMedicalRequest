"""Everything the program writes to disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import pipeline
from .schemas import SourceDocument


def save_extractions(folder: Path, documents: list[SourceDocument]) -> None:
    for document in documents:
        name = Path(document.filename).with_suffix(".json").name
        _write_json(folder / "extractions" / name, document.model_dump(mode="json"))


def save_results(
    folder: Path, result: pipeline.Review, documents: list[SourceDocument], source: str
) -> dict[str, Any]:
    """Write output.json and details.json, and return the content of output.json."""
    output = pipeline.build_output(result).model_dump(mode="json")
    _write_json(folder / "output.json", output)
    _write_json(folder / "details.json", pipeline.build_details(result, documents, source))
    return output


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

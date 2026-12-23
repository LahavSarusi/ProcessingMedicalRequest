"""Review one prior-authorization case.

python main.py                                        live run with Gemini
python main.py --replay tests/fixtures/extractions    no API key, saved extractions
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import ValidationError

from prior_auth import config, evidence, pipeline
from prior_auth.extractor import ExtractionError, GeminiExtractor
from prior_auth.schemas import SourceDocument

ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Review a prior-authorization case.")
    parser.add_argument("--documents", type=Path, default=ROOT / "documents", help="PDF folder")
    parser.add_argument("--output", type=Path, default=ROOT / "output", help="results folder")
    parser.add_argument(
        "--replay", type=Path, metavar="DIR", help="use saved extraction JSON files, not Gemini"
    )
    return parser.parse_args()


def extract_live(pdfs: list[Path], output: Path) -> tuple[list[SourceDocument], str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ExtractionError("GEMINI_API_KEY is not set. Copy .env.example to .env and add it.")
    model = config.gemini_model()
    extractor = GeminiExtractor(api_key, model)
    documents = [extractor.extract(pdf) for pdf in pdfs]
    for document in documents:
        name = Path(document.filename).with_suffix(".json").name
        write_json(output / "extractions" / name, document.model_dump(mode="json"))
    return documents, f"gemini:{model}"


def load_saved(folder: Path) -> tuple[list[SourceDocument], str]:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ExtractionError(f"No JSON files in {folder}")
    documents = [
        SourceDocument.model_validate_json(path.read_text(encoding="utf-8")) for path in files
    ]
    return documents, f"replay:{folder.as_posix()}"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for noisy in ("httpx", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    pdfs = sorted(args.documents.glob("*.pdf"))
    if not pdfs:
        print(f"Error: no PDF files in {args.documents}", file=sys.stderr)
        return 1
    try:
        if args.replay:
            documents, source = load_saved(args.replay)
        else:
            documents, source = extract_live(pdfs, args.output)
    except (ExtractionError, ValidationError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    quote_findings = [
        finding
        for document in documents
        for finding in evidence.check_quotes(
            document, evidence.pdf_text(args.documents / document.filename)
        )
    ]
    result = pipeline.review(documents, quote_findings)
    output = pipeline.build_output(result).model_dump(mode="json")
    write_json(args.output / "output.json", output)
    write_json(args.output / "details.json", pipeline.build_details(result, documents, source))

    print(json.dumps(output, indent=2, ensure_ascii=False))
    print(f"\n{len(result.findings)} finding(s). Full details: {args.output / 'details.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

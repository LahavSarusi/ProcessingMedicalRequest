"""Review one prior-authorization case.

python main.py                                        live run with Gemini
python main.py --replay tests/fixtures/extractions    no API key, saved extractions
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv
from pydantic import ValidationError

from prior_auth import evidence, pipeline, sources, storage
from prior_auth.extractor import ExtractionError

ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Review a prior-authorization case.")
    parser.add_argument("--documents", type=Path, default=ROOT / "documents", help="PDF folder")
    parser.add_argument("--output", type=Path, default=ROOT / "output", help="results folder")
    parser.add_argument(
        "--replay", type=Path, metavar="DIR", help="use saved extraction JSON files, not Gemini"
    )
    return parser.parse_args()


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
            documents, source = sources.load_saved(args.replay)
        else:
            documents, source = sources.extract_live(pdfs, args.output)
    except (ExtractionError, ValidationError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    quote_findings = evidence.check_all(documents, args.documents)
    result = pipeline.review(documents, quote_findings)
    output = storage.save_results(args.output, result, documents, source)

    print(json.dumps(output, indent=2, ensure_ascii=False))
    print(f"\n{len(result.findings)} finding(s). Full details: {args.output / 'details.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

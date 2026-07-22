#!/usr/bin/env python3
"""Extract-only demo — the REAL pipeline half that needs no REDCap.

Reads a PDF, runs the active domain's extraction (OCR + local LLM), and prints
the structured fields it pulled out. This is the "PDF -> structured data" step;
it does NOT connect to REDCap, so you only need a local LLM (e.g. Ollama).

    python extract_demo.py                         # uses the bundled sample
    python extract_demo.py path/to/your.pdf
"""
import json
import sys

from josepdfs import ocr
from josepdfs.domain import load_domain

pdf = sys.argv[1] if len(sys.argv) > 1 else "examples/sample_plant_note.pdf"

print(f"Reading: {pdf}")
text = ocr.pdf_to_text(pdf)
print(f"Extracted {len(text)} characters of text.\n")

domain = load_domain()
try:
    fields = domain.extract_fields(text, schema=None, pdf_path=pdf)
except Exception as e:  # noqa: BLE001
    print("Could not reach the local LLM.\n"
          f"  ({type(e).__name__}: {e})\n\n"
          "Start one first, e.g. with Ollama:\n"
          "  1. install: https://ollama.com\n"
          "  2. pull a small model:  ollama pull qwen2.5:3b-instruct\n"
          "  3. point JosePDFs at it: set LLM_MODEL=qwen2.5:3b-instruct\n"
          "  4. re-run this script.")
    sys.exit(1)

print("Structured fields (what would be validated + imported):")
print(json.dumps(fields, indent=2, ensure_ascii=False))
print("\nKeys starting with '_' are engine metadata (record id / visit date); "
      "the rest are candidate REDCap fields.")

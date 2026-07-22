#!/usr/bin/env python3
"""JosePDFs command-line entry point.

    python cli.py <pdf_or_dir>            # dry-run preview (nothing imported)
    python cli.py <pdf_or_dir> --commit   # import to REDCap

Credentials from the environment: REDCAP_API_URL, REDCAP_TOKEN.
Domain from $JOSEPDFS_DOMAIN (default: domains.example).
"""
import argparse
import os
from pathlib import Path

from josepdfs.domain import load_domain
from josepdfs.pipeline import process
from josepdfs.redcap import LiveRecords, Schema

STRUCTURAL = {"record_id", "redcap_event_name", "redcap_repeat_instrument",
              "redcap_repeat_instance"}


def main() -> None:
    ap = argparse.ArgumentParser(description="PDF -> REDCap, domain-driven")
    ap.add_argument("path", help="PDF file or directory")
    ap.add_argument("--commit", action="store_true",
                    help="actually import (default: dry-run preview)")
    args = ap.parse_args()

    domain = load_domain()
    print("Loading live schema + records ...")
    schema, live = Schema(), LiveRecords(domain)

    pdfs = (sorted(Path(args.path).glob("*.pdf")) if os.path.isdir(args.path)
            else [Path(args.path)])
    for pdf in pdfs:
        rep = process(str(pdf), schema, live, domain, commit=args.commit)
        print("\n" + "=" * 72)
        print(f"FILE: {rep['file']}")
        mode = ("NEW baseline" if rep["new_record"]
                else "UPDATE existing visit" if rep["update_existing_visit"]
                else "NEW follow-up")
        print(f"  {rep['patient_id']} -> record {rep['record_id']} | "
              f"{rep['event']} | instance {rep['instance']} | {mode}")
        data = {k: v for k, v in rep["fields_written"].items()
                if k not in STRUCTURAL and not k.endswith("_complete")}
        print(f"  FIELDS ({len(data)}):")
        for k, v in data.items():
            print(f"      {k} = {v}")
        for flag in rep["review_flags"]:
            print(f"  ⚠ {flag}")
        if rep["skipped"]:
            print(f"  SKIPPED ({len(rep['skipped'])})")
        if "import_result" in rep:
            print(f"  IMPORT: {rep['import_result']}")
    if not args.commit:
        print("\n[dry-run] Nothing imported. Re-run with --commit to import.")


if __name__ == "__main__":
    main()

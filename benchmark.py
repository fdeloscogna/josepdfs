#!/usr/bin/env python3
"""Accuracy benchmark — measure the pipeline against your own REDCap.

For each PDF, JosePDFs extracts a record and compares it, field by field, to the
row a human already entered in REDCap for that same record + visit. It reports,
per field, how often the pipeline AGREED, MISMATCHED (different value), or wrote
an EXTRA value the human left blank — so you can see exactly where extraction is
strong and where it needs work. Dry-run only: nothing is ever imported.

    python benchmark.py <pdf_or_dir> [--limit N]

Credentials from the environment (REDCAP_API_URL, REDCAP_TOKEN); domain from
$JOSEPDFS_DOMAIN. Generic: no field names are hard-coded here.
"""
import argparse
import collections
import json
import os
from pathlib import Path

from josepdfs.domain import load_domain
from josepdfs.pipeline import process
from josepdfs.redcap import Schema, LiveRecords, call

STRUCTURAL = {"record_id", "redcap_event_name", "redcap_repeat_instrument",
              "redcap_repeat_instance"}


def norm(v):
    s = str(v).strip()
    if s.lower() in ("", "nan", "none"):
        return ""
    try:
        f = float(s.replace(",", "."))
        return str(int(f)) if f == int(f) else str(round(f, 3))
    except ValueError:
        return s.lower()


def main():
    ap = argparse.ArgumentParser(description="Measure extraction accuracy vs REDCap")
    ap.add_argument("path", help="PDF file or directory")
    ap.add_argument("--limit", type=int, default=10**9)
    args = ap.parse_args()

    domain = load_domain()
    schema, live = Schema(), LiveRecords(domain)
    id_field = domain.id_field
    pdfs = (sorted(Path(args.path).glob("*.pdf")) if os.path.isdir(args.path)
            else [Path(args.path)])[:args.limit]
    print(f"Corpus: {len(pdfs)} PDFs. Scoring against REDCap...")

    agg = collections.defaultdict(collections.Counter)
    scored = 0
    for i, pdf in enumerate(pdfs, 1):
        try:
            rep = process(str(pdf), schema, live, domain, commit=False)
        except Exception as e:  # noqa: BLE001
            print(f"[{i}/{len(pdfs)}] {pdf.name}: ERROR {e}")
            continue
        written = {k: v for k, v in rep["fields_written"].items()
                   if k not in STRUCTURAL and k != id_field and not k.endswith("_complete")}
        if rep["new_record"]:
            print(f"[{i}/{len(pdfs)}] {pdf.name}: new record — no ground truth")
            continue
        rows = call("record", {"records[0]": rep["record_id"], "type": "flat"}).json()
        if rep["event"] == domain.followup_event:
            gt = next((r for r in rows if r.get("redcap_event_name") == domain.followup_event
                       and r.get(domain.fu_date_field) == written.get(domain.fu_date_field)), None)
        else:
            gt = next((r for r in rows if r.get("redcap_event_name") == domain.baseline_event), None)
        if gt is None:
            print(f"[{i}/{len(pdfs)}] {pdf.name}: visit not yet in REDCap — skipped")
            continue
        scored += 1
        a = m = e = 0
        for f, pv in written.items():
            np_, ng = norm(pv), norm(gt.get(f, ""))
            if np_ and ng and np_ == ng:
                agg[f]["agree"] += 1; a += 1
            elif np_ and ng:
                agg[f]["mismatch"] += 1; m += 1
            elif np_ and not ng:
                agg[f]["extra"] += 1; e += 1
        print(f"[{i}/{len(pdfs)}] {pdf.name}: {rep['record_id']} | agree {a} mismatch {m} extra {e}")

    ta = sum(c["agree"] for c in agg.values())
    tm = sum(c["mismatch"] for c in agg.values())
    te = sum(c["extra"] for c in agg.values())
    print(f"\n===== SCORECARD ({scored} letters scored) =====")
    print(f"agree {ta} | mismatch {tm} | extra(gt-blank) {te} | "
          f"precision {ta/(ta+tm):.1%}" if (ta + tm) else "no overlap")
    print("\nlowest-precision fields with real volume (fix these first):")
    ranked = sorted(agg.items(),
                    key=lambda kv: (kv[1]["agree"] / max(1, kv[1]["agree"] + kv[1]["mismatch"]),
                                    -kv[1]["mismatch"]))
    for f, c in ranked[:20]:
        w = c["agree"] + c["mismatch"]
        if c["mismatch"]:
            print(f"  {f:28} agree {c['agree']:2} mismatch {c['mismatch']:2} "
                  f"extra {c['extra']:2}  prec {c['agree']/max(1,w):.0%}")


if __name__ == "__main__":
    main()

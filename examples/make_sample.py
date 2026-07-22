#!/usr/bin/env python3
"""Generate the fictional sample care-note PDF used by the extract demo.
Re-run to regenerate: `python examples/make_sample.py`. Requires fpdf2 (`pip
install fpdf2`). The output PDF has a real text layer, so it reads without OCR.
"""
import os

from fpdf import FPDF

NOTE = (
    "GreenLeaf Nursery - Plant Care Log\n\n"
    "Plant ID: PLANT-042\n"
    "Date: 14/05/2024\n\n"
    "The ficus was watered today. Current height measured at 37 cm. "
    "Foliage looks healthy and green; overall condition rated good.\n\n"
    "No pests observed. Next check scheduled in two weeks."
)

pdf = FPDF()
pdf.add_page()
pdf.set_font("Helvetica", size=12)
pdf.multi_cell(0, 8, NOTE)
out = os.path.join(os.path.dirname(__file__), "sample_plant_note.pdf")
pdf.output(out)
print("wrote", out)

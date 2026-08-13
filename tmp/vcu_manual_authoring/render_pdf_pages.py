"""Rasterize the Word-exported PDF for visual QA."""

from pathlib import Path

import pypdfium2 as pdfium


HERE = Path(__file__).resolve().parent
PDF = HERE / "rendered" / "manual.pdf"
OUT = HERE / "rendered" / "pages"
OUT.mkdir(parents=True, exist_ok=True)

pdf = pdfium.PdfDocument(str(PDF))
for index in range(len(pdf)):
    page = pdf[index]
    bitmap = page.render(scale=2.0, rotation=0)
    image = bitmap.to_pil()
    image.save(OUT / f"page-{index + 1:03d}.png", optimize=True)
    page.close()
pdf.close()
print(f"pages={index + 1}; out={OUT}")

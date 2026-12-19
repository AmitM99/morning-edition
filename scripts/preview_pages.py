"""Render each PDF page to PNG so a layout can be checked by eye.

    python scripts/preview_pages.py editions/2026-12-19/edition.pdf [out_dir] [--dpi 110]
"""
import argparse
from pathlib import Path

import pymupdf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--dpi", type=int, default=110)
    a = ap.parse_args()
    pdf = Path(a.pdf)
    out = Path(a.out) if a.out else pdf.parent / "pages"
    out.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf)
    for i, page in enumerate(doc, 1):
        page.get_pixmap(dpi=a.dpi).save(out / f"page-{i:02d}.png")
    print(f"{len(doc)} pages -> {out}")


if __name__ == "__main__":
    main()

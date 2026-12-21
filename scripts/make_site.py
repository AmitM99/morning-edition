"""Build _site/ for static hosting: index.html = latest edition, plus an archive page."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDITIONS = ROOT / "editions"
SITE = ROOT / "_site"


def main() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    days = sorted([d for d in EDITIONS.iterdir() if d.name[:1].isdigit() and (d / "edition.html").exists()], reverse=True)
    if not days:
        (SITE / "index.html").write_text("<p>No edition yet.</p>", encoding="utf-8")
        return
    shutil.copy(days[0] / "edition.html", SITE / "index.html")
    if (days[0] / "edition.pdf").exists():
        shutil.copy(days[0] / "edition.pdf", SITE / "today.pdf")
        # Line 1: the edition's own date, so the Kindle names the file by it (not by its clock)
        # and can tell when today's paper is not out yet. Line 2: the PDF's size in bytes, so a
        # same-day rebuild is downloaded again.
        size = (SITE / "today.pdf").stat().st_size
        (SITE / "today.txt").write_text(f"{days[0].name}\n{size}\n", encoding="utf-8")
    links = []
    for d in days[:30]:
        (SITE / d.name).mkdir()
        shutil.copy(d / "edition.html", SITE / d.name / "index.html")
        links.append(f'<li><a href="{d.name}/">{d.name}</a></li>')
    (SITE / "archive.html").write_text(
        '<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><title>ארכיון</title>'
        f'<body style="font-family:serif;max-width:30em;margin:2em auto"><h1>ארכיון</h1><ul>{"".join(links)}</ul>',
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

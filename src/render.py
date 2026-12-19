"""Edition JSON -> HTML (+ PDF). Fonts are inlined so the output works offline."""
import base64
import io
import re
from pathlib import Path

import qrcode
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parent.parent

WEATHER = {0: "בהיר", 1: "בהיר ברובו", 2: "מעונן חלקית", 3: "מעונן", 45: "ערפל",
           51: "טפטוף", 61: "גשם קל", 63: "גשם", 65: "גשם חזק", 80: "ממטרים", 95: "סופת רעמים"}


def qr_data_uri(url: str) -> str:
    img = qrcode.make(url, box_size=4, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def inline_fonts(css: str) -> str:
    def repl(m: re.Match) -> str:
        data = (ROOT / m.group(1)).read_bytes()
        return "url(data:font/woff;base64," + base64.b64encode(data).decode() + ")"
    return re.sub(r"url\((fonts/[^)]+)\)", repl, css)


def _marks(paragraphs: list[str]) -> list:
    from markupsafe import Markup, escape
    order: dict[str, int] = {}
    out = []
    for p in paragraphs or []:
        def rep(m):
            n = order.setdefault(m.group(1).lower(), len(order) + 1)
            return f"<b>{escape(m.group(1))}</b><sup>{n}</sup>"
        out.append(Markup(re.sub(r"\[\[(.+?)\]\]", rep, str(escape(p)))))
    return out


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    env.filters["qr"] = qr_data_uri
    env.filters["marks"] = _marks
    env.filters["paras"] = lambda t: [x.strip() for x in re.split(r"\n\s*\n|\n", t or "") if x.strip()]
    return env


def _ctx(edition: dict, paper: dict) -> dict:
    return {
        "ed": edition, "paper": paper, "weather_text": WEATHER,
        "css": (ROOT / "templates" / "paper.css").read_text(encoding="utf-8"),
        "fonts_css": inline_fonts((ROOT / "templates" / "fonts.css").read_text(encoding="utf-8")),
    }


def render_html(edition: dict, paper: dict) -> str:
    return _env().get_template("paper.html.j2").render(**_ctx(edition, paper))


def render_masthead_compare(edition: dict, paper: dict) -> str:
    return _env().get_template("masthead_compare.html.j2").render(**_ctx(edition, paper))


def html_to_pdf(html: str, path: Path) -> bool:
    try:
        from weasyprint import HTML
        HTML(string=html, base_url=str(ROOT)).write_pdf(path)
        return True
    except Exception as exc:
        print(f"[render] PDF skipped: {exc}")
        return False


def write_outputs(html: str, out_dir: Path, pdf: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "edition.html"
    html_path.write_text(html, encoding="utf-8")
    result = {"html": html_path}
    if pdf and html_to_pdf(html, out_dir / "edition.pdf"):
        result["pdf"] = out_dir / "edition.pdf"
    return result

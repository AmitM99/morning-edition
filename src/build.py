"""Entry point: python -m src.build [--mock] [--no-pdf]"""
import argparse
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from dotenv import load_dotenv

from . import fetch, render, deliver, images
from .schema import validate

ROOT = Path(__file__).resolve().parent.parent
HE_MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי",
             "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
HE_DAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
FIRST_EDITION = dt.date(2026, 12, 19)


def build_live(cfg: dict, today: dt.date) -> dict:
    from . import compose
    client = compose.client()
    secs, feeds, paper = cfg["sections"], cfg["feeds"], cfg["paper"]
    ed = {"sections": [], "english": None, "almanac": None, "weather": None}

    for key, s in secs.items():
        if not s.get("enabled") or key in ("english", "almanac", "weather"):
            continue
        raw = fetch.fetch_section(s, feeds)
        if not raw:
            continue
        try:
            sec = compose.compose_section(client, key, s, raw, cfg.get("depth"), cfg.get("models"))
            by_url = {r["url"]: r.get("image", "") for r in raw}
            if sec.get("lead"):
                sec["lead"]["image"] = by_url.get(sec["lead"].get("url"), "")
            ed["sections"].append(sec)
        except Exception as exc:
            print(f"[build] section {key} failed: {exc}")

    if secs.get("english", {}).get("enabled"):
        raw = fetch.fetch_section(secs["english"], feeds)
        if raw:
            ed["english"] = compose.compose_english(client, secs["english"], raw)
    if secs.get("almanac", {}).get("enabled"):
        ed["almanac"] = compose.compose_almanac(client, today.isoformat())
    if secs.get("weather", {}).get("enabled"):
        ed["weather"] = fetch.fetch_weather(paper["lat"], paper["lon"], paper["timezone"])
    return ed


def main() -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="use sample/mock_edition.json, no network/API")
    ap.add_argument("--from", dest="src", help="render an existing edition JSON (e.g. a hand-made sketch)")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--mastheads", action="store_true", help="also render a sheet comparing the 3 mastheads")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config" / "sections.yaml").read_text(encoding="utf-8"))
    today = dt.datetime.now(ZoneInfo(cfg["paper"]["timezone"])).date()

    if args.src:
        ed = json.loads((ROOT / args.src).read_text(encoding="utf-8"))
    elif args.mock:
        ed = json.loads((ROOT / "sample" / "mock_edition.json").read_text(encoding="utf-8"))
    else:
        ed = build_live(cfg, today)

    if args.src and ed.get("date"):
        today = dt.date.fromisoformat(ed["date"])
    ed["date"] = today.isoformat()
    ed["date_he"] = f"יום {HE_DAYS[today.weekday()]}, {today.day} ב{HE_MONTHS[today.month - 1]} {today.year}"
    ed["number"] = max(1, (today - FIRST_EDITION).days + 1)

    # front-page photo, processed for E Ink
    front = ed["sections"][0].get("lead") if ed.get("sections") else None
    if front and front.get("image"):
        src = front["image"] if front["image"].startswith("http") else str(ROOT / front["image"])
        front["image_data"] = images.to_data_uri(src, ratio=0.4)

    problems = validate(ed)
    if problems:
        print("[build] validation:", *problems, sep="\n  ")

    out_dir = ROOT / "editions" / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "edition.json").write_text(json.dumps(ed, ensure_ascii=False, indent=2), encoding="utf-8")

    html = render.render_html(ed, cfg["paper"])
    files = render.write_outputs(html, out_dir, pdf=not args.no_pdf)
    if args.mastheads:
        render.html_to_pdf(render.render_masthead_compare(ed, cfg["paper"]), out_dir / "mastheads.pdf")
        files["mastheads"] = out_dir / "mastheads.pdf"
    print("[build] wrote:", *[str(p) for p in files.values()])
    if not (args.mock or args.src):
        deliver.deliver(files)


if __name__ == "__main__":
    main()

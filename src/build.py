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


COUNTS = {"front": 7, "tech": 3, "economy": 3, "curious": 3, "sports": 6}
VOCAB_LOG = ROOT / "data" / "vocab_log.json"
REVIEW_WEEKDAY = 4  # Friday


def _vocab_log() -> list[dict]:
    try:
        return json.loads(VOCAB_LOG.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _remember_vocab(ed: dict) -> None:
    """Append today's phrases to data/vocab_log.json (committed by the daily workflow)."""
    e = ed.get("english")
    if not e or not e.get("vocab"):
        return
    log = [x for x in _vocab_log() if x["date"] != ed["date"]]
    log += [{"date": ed["date"], "phrase": v["phrase"], "meaning_he": v.get("meaning_he", ""),
             "example": v.get("example", "")} for v in e["vocab"]]
    VOCAB_LOG.parent.mkdir(exist_ok=True)
    VOCAB_LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")


def _weekly_review(today: dt.date, n: int = 5) -> list[dict]:
    """On Fridays: n phrases from the past 7 days (not today), spread across days."""
    if today.weekday() != REVIEW_WEEKDAY:
        return []
    week = [x for x in _vocab_log()
            if 1 <= (today - dt.date.fromisoformat(x["date"])).days <= 7]
    by_day: dict[str, list] = {}
    for x in week:
        by_day.setdefault(x["date"], []).append(x)
    picked, i = [], 0
    while len(picked) < n and any(by_day.values()):
        for d in sorted(by_day):
            if by_day[d] and len(picked) < n:
                picked.append(by_day[d].pop(i % 1))
    return picked


def _recent(today: dt.date, url_days: int = 14, headline_days: int = 2) -> dict:
    """What earlier editions already ran (from editions/*/edition.json, which the workflow commits),
    so a story or the English article is not picked again on the next days."""
    urls, headlines = set(), []
    for back in range(1, url_days + 1):
        day = today - dt.timedelta(days=back)
        try:
            ed = json.loads((ROOT / "editions" / day.isoformat() / "edition.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        if (ed.get("english") or {}).get("url"):
            urls.add(ed["english"]["url"])
        for sec in ed.get("sections", []):
            for st in sec.get("stories", []):
                if st.get("url"):
                    urls.add(st["url"])
                if back <= headline_days and st.get("headline"):
                    headlines.append(st["headline"])
    return {"urls": urls, "headlines": headlines}


def _tables(s: dict) -> list[dict]:
    """League tables from ONE, trimmed: top rows + the team we follow."""
    spec = [("ליגת העל", s.get("one_leagues", {}).get("ligat_haal"), 'בית"ר ירושלים', 6),
            ("לה ליגה", s.get("one_leagues", {}).get("laliga"), "ברצלונה", 5)]
    out = []
    for title, lid, mine, top in spec:
        rows = fetch.fetch_one_table(lid) if lid else []
        if not rows:
            continue
        keep = rows[:top]
        mine_row = next((r for r in rows if r["team"] == mine), None)
        if mine_row and mine_row not in keep:
            keep.append(dict(mine_row, gap=True))
        for r in keep:
            r["mine"] = r["team"] == mine
        out.append({"title": title, "rows": keep})
    return out


def _section(key: str, s: dict, cfg: dict) -> dict | None:
    from . import agents, compose, telegram
    feeds, depth, models = cfg["feeds"], cfg["depth"], cfg["models"]
    raw = fetch.fetch_section(s, feeds)
    if not raw:
        print(f"[build] {key}: no items")
        return None
    recent = cfg.get("_recent", {"urls": set(), "headlines": []})
    fresh = [it for it in raw if it.get("url") not in recent["urls"]]
    if len(fresh) >= COUNTS.get(key, 3):  # never drop below what the section needs
        raw = fresh
    signal = fetch.fetch_section(s, feeds, key="signal_feeds") if s.get("signal_feeds") else []
    also, topics = [], []
    if key == "front":  # the reporter reads the whole day (feeds, world, Telegram) and sets the agenda
        picks, topics, also = agents.report(s, raw, agents.channel_signal(s) + signal, COUNTS["front"],
                                    models["lead"], covered=recent["headlines"])
    else:
        picks = compose.select(s, raw, signal, COUNTS.get(key, 3), models["items"], covered=recent["headlines"])
    if not picks:
        print(f"[build] {key}: nothing picked")
        return None
    mat = compose.material(raw, picks, fetch.full_text)
    base = {"key": key, "title": s["title"], "title_en": s.get("title_en", ""), "subtitle": s["subtitle"],
            "numbered": s.get("numbered", False)}
    if s.get("format") == "updates":
        posts = []
        for h in s.get("telegram", []):
            try:
                posts += telegram.fetch_channel(h, min_chars=40)[-40:]
            except Exception as exc:
                print(f"[build] telegram {h}: {exc}")
        tables = _tables(s)
        board = [b for b in (fetch.fetch_team_board(tid, name) for name, tid in s.get("one_teams", {}).items()) if b]
        tables = {"tables": tables, "board": board}
        out = compose.write_sports(s, mat, posts, tables, models["lead"])
        return {**base, "tables": tables["tables"], "board": board,
                "groups": [g for g in out.get("groups", []) if g.get("updates")],
                "material": {"articles": mat, "telegram": posts}}

    extra = ""
    if s.get("explainer"):
        extra += ('\nבנוסף, מפתח "box": {"title": "מושג היום", "term": מושג כלכלי אחד שקשור לאחת הידיעות, '
                  '"text": הסבר פשוט ב-3 משפטים עם דוגמה מהידיעה}.')
    if s.get("career_box"):
        extra += ('\nבנוסף, מפתח "box": {"title": "קריירה", "text": טיפ מעשי אחד (2–3 משפטים) לסטודנט שמחפש משרה ראשונה '
                  'בדאטה, מוצר או דיפנס-טק. טיפ כללי, בלי עובדות חדשותיות ובלי שמות חברות}.')
    if s.get("telegram"):
        posts = []
        for h in s["telegram"]:  # top 3 per channel, so one big channel can't fill the box
            try:
                posts += sorted(telegram.fetch_channel(h, min_chars=80), key=lambda p: p["views"], reverse=True)[:3]
            except Exception as exc:
                print(f"[build] telegram {h}: {exc}")
        if posts:
            tg = "\n".join(f"- ({p['channel']}, {p['views']} צפיות) {p['text'][:350]}" for p in posts[:12])
            extra += ('\nבנוסף, מפתח "channels": 2–3 דברים גדולים מערוצי הטלגרם שלמטה, כל אחד משפט אחד במילים שלך: '
                      'כל פריט מערוץ אחר, אם יש. [{"text": "", "channel": "שם הערוץ בעברית"}]. בלי תוויות "לא מאומת": רק שם הערוץ.'
                      f'\nטלגרם:\n{tg}')
    out = compose.write_section(s, mat, depth, models["lead"], extra)
    stories = out.get("stories", [])
    for k, st in enumerate(stories):  # the QR / link must be one of the picked sources, never a model guess
        allowed = [src["url"] for src in mat[k]["sources"]] if k < len(mat) else []
        if allowed and st.get("url") not in allowed:
            st["url"] = allowed[0]
    for k, st in enumerate(stories):  # QR only on the flagship (story 1)
        if k < len(topics):
            st["topic"] = topics[k]
        st["qr"] = k == 0
        st["flag"] = k == 0
    images = {src["url"]: src.get("image", "") for st in mat for src in st["sources"]}
    for st in stories:
        st["image"] = images.get(st.get("url"), "")
    if stories and not stories[0]["image"]:  # front photo: any picked source with an image
        stories[0]["image"] = next((src["image"] for src in mat[0]["sources"] if src.get("image")), "") if mat else ""
    return {**base, "stories": stories, "box": out.get("box"), "channels": out.get("channels"),
            "also": also, "material": mat}


def _english(s: dict, cfg: dict) -> dict | None:
    from . import compose
    used = cfg.get("_recent", {}).get("urls", set())
    # One pool: AI blogs and researchers plus the Guardian's long pieces. No source is preferred;
    # the picker chooses the most interesting and useful read for the reader.
    sources = [cfg["feeds"][k] for k in s.get("ai_feeds", []) if k in cfg["feeds"]]
    pool = fetch.fetch_ai_reads(sources, s.get("ai_days", 4)) + fetch.fetch_guardian()
    pool = [p for p in pool if p["url"] not in used]
    if not pool:
        return None
    e = compose.write_english(s, pool[:45], cfg["models"]["items"], cfg["models"]["lead"],
                              known=[x["phrase"] for x in _vocab_log()],
                              text_of=lambda u: fetch.full_text(u, 2600))
    import re
    order: dict[str, int] = {}
    for p in e.get("paragraphs", []):
        for m in re.finditer(r"\[\[(.+?)\]\]", p):
            order.setdefault(m.group(1).lower(), len(order) + 1)
    words = sum(len(p.replace("[[", "").replace("]]", "").split()) for p in e.get("paragraphs", []))
    e["words"], e["minutes"] = words, max(1, round(words / 150))
    nxt = len(order) + 1
    for v in e.get("vocab", []):
        n = order.get(v.get("phrase", "").lower())
        if n is None:
            n, nxt = nxt, nxt + 1
        v["n"] = n
    e["vocab"] = sorted(e.get("vocab", []), key=lambda v: v["n"])
    return e


def _front_or_notice(front: dict | None, retry, s: dict) -> dict:
    """The front is never dropped silently: one more try, then a section that says it is missing."""
    if not (front and front.get("stories")):
        print("[build] front failed, trying again")
        front = retry()
    if front and front.get("stories"):
        return front
    print("::warning::front page is missing from today's edition")
    return {"key": "front", "title": s["title"], "title_en": s.get("title_en", ""), "subtitle": s["subtitle"],
            "stories": [], "missing": True}


def build_live(cfg: dict, today: dt.date) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    from . import agents, compose
    secs, paper = cfg["sections"], cfg["paper"]
    ed = {"sections": [], "english": None, "almanac": None, "weather": None}
    keys = [k for k, s in secs.items() if s.get("enabled") and k not in ("english", "almanac", "weather")]
    cfg = {**cfg, "_recent": _recent(today)}

    def safe(fn, *a):
        try:
            return fn(*a)
        except Exception as exc:  # one failed section must not kill the edition
            print(f"[build] {fn.__name__}{a[:1]} failed: {exc}")
            return None

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(safe, _section, k, secs[k], cfg) for k in keys}
        f_en = ex.submit(safe, _english, secs["english"], cfg) if secs.get("english", {}).get("enabled") else None
        f_alm = (ex.submit(safe, compose.compose_almanac, today.isoformat(), cfg["models"]["items"])
                 if secs.get("almanac", {}).get("enabled") else None)
        done = {k: f.result() for k, f in futs.items()}
        if "front" in done:
            done["front"] = _front_or_notice(done["front"], lambda: safe(_section, "front", secs["front"], cfg),
                                             secs["front"])
        ed["sections"] = [s for s in done.values() if s]
        ed["english"] = f_en.result() if f_en else None
        if ed["english"]:
            ed["english"]["review"] = _weekly_review(today)
        ed["almanac"] = f_alm.result() if f_alm else None
    agents.edit(ed, cfg["models"]["lead"])  # the editor; on failure the draft goes out as is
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
    front = next((s["stories"][0] for s in ed.get("sections", []) if s["key"] == "front" and s.get("stories")), None)
    if front and front.get("image"):
        src = front["image"] if front["image"].startswith("http") else str(ROOT / front["image"])
        front["image_data"] = images.to_data_uri(src, ratio=0.4)

    problems = validate(ed)
    if problems:
        print("[build] validation:", *problems, sep="\n  ")

    out_dir = ROOT / "editions" / ("_mock" if args.mock else today.isoformat())  # mock never overwrites a real edition
    out_dir.mkdir(parents=True, exist_ok=True)
    if not (args.mock or args.src):
        _remember_vocab(ed)
    material = {s["key"]: s.pop("material", None) for s in ed.get("sections", [])}
    if "draft" in ed:  # the text before the editor, local only
        material["_draft"] = ed.pop("draft")
    if any(material.values()):  # keep the raw material so any story can be audited later
        (out_dir / "material.json").write_text(json.dumps(material, ensure_ascii=False, indent=1), encoding="utf-8")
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

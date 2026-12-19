"""Source audit: what can we actually get from each source?

Run from your own machine or GitHub Actions (the build sandbox can't reach news sites):
    python scripts/audit_sources.py            -> prints a table + writes docs/SOURCE_AUDIT.md

For each RSS feed: does it load, how many items, is there a summary/image,
and for the newest article: does robots.txt allow it, is it paywalled, how much text we can extract.
For each Telegram channel: does the preview load, posts count, median length, max views.
"""
import statistics
import sys
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

import feedparser
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.fetch import _image_of  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PAYWALL_HINTS = ("למנויים בלבד", "subscribers only", "subscribe to continue", "content_tier: premium", "isPay\":1")


def robots_ok(url: str) -> bool:
    p = urlparse(url)
    rp = urllib.robotparser.RobotFileParser(f"{p.scheme}://{p.netloc}/robots.txt")
    try:
        rp.read()
        return rp.can_fetch("*", url)
    except Exception:
        return True


def article_text(url: str) -> tuple[int, bool]:
    import trafilatura
    html = trafilatura.fetch_url(url) or ""
    paywall = any(h.lower() in html.lower() for h in PAYWALL_HINTS)
    text = trafilatura.extract(html) or ""
    return len(text.split()), paywall


def audit_feed(key: str, f: dict) -> dict:
    row = {"source": f["name"], "key": key, "rss": "✗", "items": 0, "summary": "", "image": "",
           "robots": "", "paywall": "", "words": 0}
    d = feedparser.parse(f["url"])
    if not d.entries:
        return row
    row.update(rss="✓", items=len(d.entries))
    e = d.entries[0]
    row["summary"] = "✓" if len(e.get("summary", "")) > 80 else "קצר"
    row["image"] = "✓" if _image_of(e) else "✗"
    link = e.get("link", "")
    if link:
        ok = robots_ok(link)
        row["robots"] = "✓" if ok else "✗ חסום"
        if ok:
            try:
                row["words"], pw = article_text(link)
                row["paywall"] = "✗ נעול" if pw or row["words"] < 150 else "✓ פתוח"
            except Exception:
                row["paywall"] = "?"
    return row


def main() -> None:
    cfg = yaml.safe_load((ROOT / "config" / "sections.yaml").read_text(encoding="utf-8"))
    rows = [audit_feed(k, f) for k, f in cfg["feeds"].items()]
    lines = ["| מקור | RSS | פריטים | תקציר | תמונה | robots | גישה לכתבה | מילים |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['source']} | {r['rss']} | {r['items']} | {r['summary']} | {r['image']} | {r['robots']} | {r['paywall']} | {r['words']} |")

    tg = cfg.get("telegram", {}).get("channels", [])
    if tg:
        from src.telegram import fetch_channel
        lines += ["", "| ערוץ טלגרם | נטען | פוסטים | אורך חציוני (תווים) | צפיות מקס' |", "|---|---|---|---|---|"]
        for ch in tg:
            try:
                posts = fetch_channel(ch["handle"])
                med = int(statistics.median([len(p["text"]) for p in posts])) if posts else 0
                lines.append(f"| {ch['name']} | ✓ | {len(posts)} | {med} | {max((p['views'] for p in posts), default=0):,} |")
            except Exception as exc:
                lines.append(f"| {ch['name']} | ✗ {exc.__class__.__name__} | | | |")

    out = "# Source audit\n\n" + "\n".join(lines) + "\n"
    (ROOT / "docs" / "SOURCE_AUDIT.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()

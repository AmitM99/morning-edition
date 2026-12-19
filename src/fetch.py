"""Collect raw material: RSS items and weather. No AI here."""
import json
import re
import urllib.request

import feedparser


IMG_RE = re.compile(r'<img[^>]+src="([^"]+)"', re.I)


def _image_of(e) -> str:
    """Best-effort image URL from an RSS entry (media:content, thumbnail, enclosure, or <img> in summary)."""
    for key in ("media_content", "media_thumbnail"):
        for m in e.get(key, []) or []:
            if m.get("url"):
                return m["url"]
    for enc in e.get("enclosures", []) or []:
        if enc.get("type", "").startswith("image") and enc.get("href"):
            return enc["href"]
    m = IMG_RE.search(e.get("summary", "") or "")
    return m.group(1) if m else ""


def fetch_feed(url: str, limit: int = 15) -> list[dict]:
    parsed = feedparser.parse(url)
    out = []
    for e in parsed.entries[:limit]:
        out.append({
            "title": e.get("title", "").strip(),
            "summary": re.sub(r"<[^>]+>", "", e.get("summary") or "")[:600],
            "url": e.get("link", ""),
            "published": e.get("published", ""),
            "image": _image_of(e),
        })
    return out


def fetch_section(section_cfg: dict, feeds_cfg: dict) -> list[dict]:
    items = []
    for key in section_cfg.get("feeds", []):
        feed = feeds_cfg[key]
        try:
            for it in fetch_feed(feed["url"]):
                it["source"] = feed["name"]
                items.append(it)
        except Exception as exc:  # one broken feed must not kill the edition
            print(f"[fetch] {key} failed: {exc}")
    return items


def fetch_weather(lat: float, lon: float, tz: str) -> dict | None:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&timezone={tz}"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weathercode"
        "&forecast_days=1"
    )
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            d = json.load(r)["daily"]
        return {
            "max": round(d["temperature_2m_max"][0]),
            "min": round(d["temperature_2m_min"][0]),
            "rain": d["precipitation_probability_max"][0],
            "code": d["weathercode"][0],
        }
    except Exception as exc:
        print(f"[fetch] weather failed: {exc}")
        return None

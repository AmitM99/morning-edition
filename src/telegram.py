"""Read public Telegram channels via the web preview (t.me/s/<channel>). No login, no API key.

Telegram posts are short (often one line), so we use them as a SIGNAL, not as depth:
- which events are big right now (views, repeated across channels)
- a "from the channels" box, labelled with the channel name only (no "unverified" tag).
"""
import datetime as dt
import re

from bs4 import BeautifulSoup

from .fetch import http_get

UA = {"User-Agent": "Mozilla/5.0 (morning-edition personal reader)"}


def _views(s: str) -> int:
    s = s.strip().upper()
    mult = 1_000_000 if s.endswith("M") else 1_000 if s.endswith("K") else 1
    try:
        return int(float(s.rstrip("MK")) * mult)
    except ValueError:
        return 0


def _page(handle: str, before: int | None) -> list[dict]:
    url = f"https://t.me/s/{handle}" + (f"?before={before}" if before else "")
    soup = BeautifulSoup(http_get(url, headers=UA), "html.parser")
    posts = []
    for msg in soup.select(".tgme_widget_message"):
        text_el = msg.select_one(".tgme_widget_message_text")
        text = text_el.get_text(" ", strip=True) if text_el else ""
        views_el = msg.select_one(".tgme_widget_message_views")
        time_el = msg.select_one(".tgme_widget_message_date time")
        link_el = msg.select_one(".tgme_widget_message_date")
        num = (msg.get("data-post") or "").rsplit("/", 1)[-1]
        posts.append({
            "channel": handle,
            "id": int(num) if num.isdigit() else None,
            "text": re.sub(r"\s+", " ", text)[:1200],
            "views": _views(views_el.get_text()) if views_el else 0,
            "time": time_el.get("datetime", "") if time_el else "",
            "url": link_el.get("href", url) if link_el else url,
            "has_media": bool(msg.select_one(".tgme_widget_message_photo_wrap, video")),
        })
    return posts


def fetch_channel(handle: str, min_chars: int = 0, hours: int = 26, max_pages: int = 4) -> list[dict]:
    """Posts from the last `hours`. One preview page holds about 20 posts, so busy channels need several."""
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
    posts, before = [], None
    for _ in range(max_pages):
        page = _page(handle, before)
        posts = page + posts
        ids = [p["id"] for p in page if p["id"]]
        times = [dt.datetime.fromisoformat(p["time"]) for p in page if p["time"]]
        if not ids or not times or min(times) < since:
            break
        before = min(ids)
    return [p for p in posts if len(p["text"]) >= min_chars
            and (not p["time"] or dt.datetime.fromisoformat(p["time"]) >= since)]


def top_posts(handles: list[str], n: int = 15, min_chars: int = 120) -> list[dict]:
    """Longest/most-viewed recent posts across channels, as raw material for Claude."""
    allp = []
    for h in handles:
        try:
            allp += fetch_channel(h, min_chars=min_chars)
        except Exception as exc:
            print(f"[telegram] {h} failed: {exc}")
    allp.sort(key=lambda p: p["views"], reverse=True)
    return allp[:n]

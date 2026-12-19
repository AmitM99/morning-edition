"""Read public Telegram channels via the web preview (t.me/s/<channel>). No login, no API key.

Telegram posts are short (often one line), so we use them as a SIGNAL, not as depth:
- which events are big right now (views, repeated across channels)
- a "from the channels" box, marked as unverified unless a mainstream source confirms it.
"""
import re
import urllib.request

from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (morning-edition personal reader)"}


def _views(s: str) -> int:
    s = s.strip().upper()
    mult = 1_000_000 if s.endswith("M") else 1_000 if s.endswith("K") else 1
    try:
        return int(float(s.rstrip("MK")) * mult)
    except ValueError:
        return 0


def fetch_channel(handle: str, min_chars: int = 0) -> list[dict]:
    url = f"https://t.me/s/{handle}"
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        soup = BeautifulSoup(r.read(), "html.parser")
    posts = []
    for msg in soup.select(".tgme_widget_message"):
        text_el = msg.select_one(".tgme_widget_message_text")
        text = text_el.get_text(" ", strip=True) if text_el else ""
        if len(text) < min_chars:
            continue
        views_el = msg.select_one(".tgme_widget_message_views")
        time_el = msg.select_one("time")
        link_el = msg.select_one(".tgme_widget_message_date")
        posts.append({
            "channel": handle,
            "text": re.sub(r"\s+", " ", text)[:1200],
            "views": _views(views_el.get_text()) if views_el else 0,
            "time": time_el.get("datetime", "") if time_el else "",
            "url": link_el.get("href", url) if link_el else url,
            "has_media": bool(msg.select_one(".tgme_widget_message_photo_wrap, video")),
        })
    return posts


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

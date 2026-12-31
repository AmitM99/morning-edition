"""Collect raw material: RSS items, full article text, Guardian, ONE tables, weather. No AI here.

Every request identifies itself honestly (UA below) and respects robots.txt for article pages.
"""
import calendar
import datetime as dt
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from functools import lru_cache

import feedparser

try:  # python.org builds on macOS ship without CA certs
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # pragma: no cover
    _CTX = ssl.create_default_context()

UA = "MeredTimes/0.2 (personal morning newspaper; one reader)"
IMG_RE = re.compile(r'<img[^>]+src="([^"]+)"', re.I)


def http_get(url: str, timeout: int = 20, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return r.read()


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


def fetch_feed(url: str, limit: int = 12, hours: int | None = None) -> list[dict]:
    """Latest `limit` entries; with `hours`, only entries published within that window (undated ones stay)."""
    parsed = feedparser.parse(url, agent=UA)
    out = []
    for e in parsed.entries:
        if len(out) >= limit:
            break
        t = e.get("published_parsed") or e.get("updated_parsed")
        if hours and t and time.time() - calendar.timegm(t) > hours * 3600:
            continue
        out.append({
            "title": e.get("title", "").strip(),
            "summary": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", e.get("summary") or "")).strip()[:500],
            "url": e.get("link", ""),
            "published": e.get("published", ""),
            "image": _image_of(e),
        })
    return out


def fetch_section(section_cfg: dict, feeds_cfg: dict, key: str = "feeds", limit: int = 12) -> list[dict]:
    items = []
    hours = section_cfg.get("window_hours")
    limit = section_cfg.get("per_feed", limit)
    for fk in section_cfg.get(key, []):
        feed = feeds_cfg[fk]
        try:
            for it in fetch_feed(feed["url"], limit, hours):
                it["source"] = feed["name"]
                items.append(it)
        except Exception as exc:  # one broken feed must not kill the edition
            print(f"[fetch] {fk} failed: {exc}")
    for i, it in enumerate(items):
        it["id"] = i
    return items


# ---------- full article text ----------

@lru_cache(maxsize=64)
def _robots(netloc_scheme: str) -> urllib.robotparser.RobotFileParser | None:
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(http_get(f"{netloc_scheme}/robots.txt", timeout=10).decode("utf-8", "ignore").splitlines())
        return rp
    except Exception:
        return None  # no robots.txt reachable: treat as allowed


def robots_ok(url: str) -> bool:
    p = urllib.parse.urlparse(url)
    rp = _robots(f"{p.scheme}://{p.netloc}")
    return True if rp is None else rp.can_fetch(UA, url)


def _ld_body(html: str) -> str:
    """articleBody from JSON-LD (NewsArticle), which some sites (e.g. Maariv) fill with the whole article."""
    best = ""
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                body = x.get("articleBody")
                if isinstance(body, str) and len(body) > len(best):
                    best = body
                stack.extend(v for v in x.values() if isinstance(v, (dict, list)))
            elif isinstance(x, list):
                stack.extend(x)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", best)).strip()


def full_text(url: str, max_words: int = 1400) -> str:
    """Main text of an article page, or '' if blocked / not extractable."""
    if not url or not robots_ok(url):
        return ""
    try:
        import trafilatura
        html = http_get(url).decode("utf-8", "ignore")
        text = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
        ld = _ld_body(html)
        if len(ld.split()) > len(text.split()) * 1.2:  # JSON-LD holds the fuller article
            text = ld
    except Exception as exc:
        print(f"[fetch] text failed {url[:70]}: {exc.__class__.__name__}")
        return ""
    words = text.split()
    return " ".join(words[:max_words]) if len(words) >= 120 else ""


# ---------- Guardian Open Platform ----------

def fetch_guardian(days: int = 3, min_words: int = 1100) -> list[dict]:
    """Recent long pieces (tech, business, science, long read) with full body text."""
    key = os.getenv("GUARDIAN_API_KEY", "").strip()
    if not key:
        print("[fetch] GUARDIAN_API_KEY missing")
        return []
    import datetime as dt
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    q = urllib.parse.urlencode({
        "section": "technology|business|science|news", "from-date": since, "order-by": "newest",
        "show-fields": "bodyText,wordcount,trailText,thumbnail", "page-size": 50, "api-key": key,
    })
    try:
        res = json.loads(http_get(f"https://content.guardianapis.com/search?{q}"))["response"]["results"]
    except Exception as exc:
        print(f"[fetch] guardian failed: {exc.__class__.__name__}")
        return []
    out = []
    for r in res:
        f = r.get("fields", {})
        wc = int(f.get("wordcount") or 0)
        if wc < min_words:
            continue
        if r.get("sectionId") == "news" and "the-long-read" not in r.get("id", ""):
            continue
        if "/live/" in r.get("id", "") or r.get("type") == "liveblog":
            continue
        out.append({"title": r["webTitle"], "url": r["webUrl"], "source": "The Guardian",
                    "section": r.get("sectionName"), "published": r.get("webPublicationDate", "")[:10],
                    "words": wc, "trail": re.sub(r"<[^>]+>", "", f.get("trailText", "")),
                    "text": " ".join(f.get("bodyText", "").split()[:2600])})
    return out


# ---------- AI reads for English Practice (RSS + sitemaps) ----------

def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def fetch_ai_reads(sources: list[dict], days: int = 4, per_feed: int = 25) -> list[dict]:
    """Recent AI posts. A source is {url, name} (RSS/Atom) or {sitemap, match, name} for sites
    without a feed. Body text comes from the feed when it carries the whole post; otherwise
    it is left empty and fetched (robots-checked) only for the piece that gets picked."""
    now, out = time.time(), []
    for src in sources:
        try:
            if src.get("sitemap"):
                xml = http_get(src["sitemap"]).decode("utf-8", "ignore")
                for loc, mod in re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", xml):
                    if not re.search(src.get("match", "."), loc):
                        continue
                    when = dt.datetime.fromisoformat(mod.replace("Z", "+00:00"))
                    if (dt.datetime.now(dt.timezone.utc) - when).days >= days:
                        continue
                    slug = loc.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
                    out.append({"title": slug[:1].upper() + slug[1:], "url": loc, "source": src["name"],
                                "published": mod[:10], "trail": f"({loc.split('/')[-2]})", "text": ""})
                continue
            for e in feedparser.parse(src["url"], agent=UA).entries[:per_feed]:
                t = e.get("published_parsed") or e.get("updated_parsed")
                if not t or (now - calendar.timegm(t)) / 86400 >= days:
                    continue
                body = _plain((e.get("content") or [{}])[0].get("value", ""))
                out.append({"title": e.get("title", "").strip(), "url": e.get("link", ""), "source": src["name"],
                            "published": time.strftime("%Y-%m-%d", t), "trail": _plain(e.get("summary", ""))[:200],
                            "text": " ".join(body.split()[:2600]) if len(body.split()) >= 500 else ""})
        except Exception as exc:  # one dead source must not stop the page
            print(f"[fetch] ai source {src.get('name')}: {exc.__class__.__name__}")
    return out


# ---------- ONE league tables (unofficial JSON; robots.txt allows /JSON/) ----------

def fetch_one_table(league_id: int) -> list[dict]:
    try:
        d = json.loads(http_get(f"https://www.one.co.il/JSON/v6/League/{league_id}/Standings/"))["Data"]
        group = d["Tables"][0]["Groups"][0]
        rows = group.get("Rows") or group.get("Teams") or []
        return [{"pos": r["Main"].get("Position"), "team": r["Name"]["Main"], "played": r["Main"].get("Matches"),
                 "pts": r["Main"].get("Points"), "gd": r["Main"].get("GoalDifference")} for r in rows]
    except Exception as exc:
        print(f"[fetch] ONE table {league_id} failed: {exc.__class__.__name__}")
        return []


def fetch_team_board(team_id: int, name: str) -> dict | None:
    """Last result and next match across all competitions, from ONE's team matches JSON."""
    try:
        d = json.loads(http_get(f"https://www.one.co.il/JSON/v6/Team/{team_id}/Matches/"))["Data"]
    except Exception as exc:
        print(f"[fetch] ONE matches {team_id} failed: {exc.__class__.__name__}")
        return None
    ms = sorted(((L["Name"]["Main"], m) for L in d.get("Leagues", []) for m in L.get("Matches", [])),
                key=lambda x: x[1].get("DateStartEpoch", 0))

    def row(lg: str, m: dict, with_score: bool) -> dict:
        home, away = m["Home"]["Name"]["Main"], m["Away"]["Name"]["Main"]
        when = m.get("DateStart", "")  # local Israel time
        out = {"comp": lg, "home": home, "away": away, "date": when[8:10] + "." + when[5:7], "time": when[11:16]}
        if with_score:
            out["hs"], out["as"] = m["Home"]["Score"]["Match"], m["Away"]["Score"]["Match"]
        tv = (m.get("TVChannel") or {}).get("Name", {}).get("Main")
        if tv and not with_score:
            out["tv"] = tv
        return out

    done = [x for x in ms if x[1].get("State") == 3]
    todo = [x for x in ms if x[1].get("State") == 1]
    return {"team": name, "last": row(*done[-1], True) if done else None, "next": row(*todo[0], False) if todo else None}


def fetch_weather(lat: float, lon: float, tz: str) -> dict | None:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&timezone={tz}"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weathercode"
        "&forecast_days=1"
    )
    try:
        d = json.loads(http_get(url, timeout=10))["daily"]
        return {
            "max": round(d["temperature_2m_max"][0]),
            "min": round(d["temperature_2m_min"][0]),
            "rain": d["precipitation_probability_max"][0],
            "code": d["weathercode"][0],
        }
    except Exception as exc:
        print(f"[fetch] weather failed: {exc}")
        return None

"""Check the free API keys in .env without printing them.

    python scripts/check_keys.py

API-FOOTBALL: plan, daily quota, and whether the current season is available for
Ligat Ha'Al, La Liga and the Champions League (the free plan may limit seasons).
Guardian: one search, and whether the full article text (bodyText) comes back.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

UA = "MeredTribune/0.1 (personal morning newspaper)"


def get(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def check_football() -> None:
    key = os.getenv("API_FOOTBALL_KEY", "").strip()
    if not key:
        print("API-FOOTBALL: ✗ API_FOOTBALL_KEY is empty in .env")
        return
    h = {"x-apisports-key": key}
    base = "https://v3.football.api-sports.io"
    try:
        st = get(f"{base}/status", h)
    except Exception as e:
        print(f"API-FOOTBALL: ✗ request failed ({e.__class__.__name__})")
        return
    if st.get("errors"):
        print(f"API-FOOTBALL: ✗ {st['errors']}")
        return
    resp = st.get("response", {})
    sub, req = resp.get("subscription", {}), resp.get("requests", {})
    print(f"API-FOOTBALL: ✓ key works · plan: {sub.get('plan')} · requests today: "
          f"{req.get('current')}/{req.get('limit_day')}")
    # Season = the year the season started (Dec 2026 -> 2026).
    season = date.today().year if date.today().month >= 7 else date.today().year - 1
    for name, league in (("Ligat Ha'Al", 383), ("La Liga", 140), ("Champions League", 2)):
        try:
            d = get(f"{base}/standings?league={league}&season={season}", h)
            if d.get("errors"):
                print(f"  {name} {season}: ✗ {d['errors']}")
            else:
                n = len(d.get("response", []))
                print(f"  {name} {season}: {'✓ standings available' if n else '✗ no data'}")
        except Exception as e:
            print(f"  {name} {season}: ✗ {e.__class__.__name__}")


def check_guardian() -> None:
    key = os.getenv("GUARDIAN_API_KEY", "").strip()
    if not key:
        print("Guardian: ✗ GUARDIAN_API_KEY is empty in .env")
        return
    q = urllib.parse.urlencode({"q": "artificial intelligence", "section": "technology",
                                "show-fields": "bodyText,wordcount", "page-size": 3, "api-key": key})
    try:
        d = get(f"https://content.guardianapis.com/search?{q}").get("response", {})
    except Exception as e:
        print(f"Guardian: ✗ request failed ({e.__class__.__name__})")
        return
    if d.get("status") != "ok":
        print(f"Guardian: ✗ {d.get('message', d.get('status'))}")
        return
    print(f"Guardian: ✓ key works · {d.get('total')} results for 'artificial intelligence'")
    for r in d.get("results", []):
        words = len(r.get("fields", {}).get("bodyText", "").split())
        print(f"  {words:>5} words · {r.get('webTitle', '')[:70]}")


if __name__ == "__main__":
    check_football()
    check_guardian()
    sys.exit(0)

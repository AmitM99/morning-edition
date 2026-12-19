"""The JSON contract between compose (Claude) and render (template)."""
from typing import TypedDict


class Story(TypedDict):
    headline: str
    summary: str          # 2-4 sentences, Claude's own words
    source: str
    url: str


class Section(TypedDict):
    key: str
    title: str
    subtitle: str
    lead: Story | None
    items: list[Story]


class VocabItem(TypedDict):
    word: str
    meaning_he: str
    example: str


class English(TypedDict):
    title: str
    source: str
    url: str
    teaser: str           # short intro in Claude's words, not copied text
    why_read: str         # Hebrew: why this piece is worth it
    vocab: list[VocabItem]
    questions: list[str]


class Almanac(TypedDict):
    word: str
    word_meaning: str
    word_example: str
    quote: str
    quote_author: str
    prompt: str


class Edition(TypedDict):
    date: str
    date_he: str
    number: int
    weather: dict | None
    sections: list[Section]
    english: English | None
    almanac: Almanac | None


def validate(ed: dict) -> list[str]:
    """Return a list of problems; empty list means OK to render."""
    problems = []
    for k in ("date", "sections"):
        if k not in ed:
            problems.append(f"missing {k}")
    for s in ed.get("sections", []):
        for it in s.get("stories") or []:
            if not it.get("url") or not it.get("sources"):
                problems.append(f"{s['key']}: story without source/url: {it.get('headline')}")
            n = len((it.get("body") or "").split())
            if n < 60:
                problems.append(f"{s['key']}: short story ({n} words): {it.get('headline')}")
    e = ed.get("english")
    if e and e.get("words", 0) < 550:
        problems.append(f"english: only {e.get('words')} words")
    return problems

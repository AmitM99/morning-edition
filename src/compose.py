"""Claude picks, summarizes and writes. Returns JSON matching src/schema.py."""
import json
import os

from anthropic import Anthropic

MODEL = os.getenv("MODEL", "claude-sonnet-5-5")

SYSTEM = """אתה העורך של עיתון בוקר אישי בעברית עבור הקורא.
כללים:
- כותבים בעברית תקנית, טון עיתונאי ענייני, בלי קלישאות.
- תקציר = 2-4 משפטים במילים שלך. לעולם לא להעתיק משפטים מהמקור.
- כותרות: עד 9 מילים. אורך התקצירים נקבע בכל בקשה.
- כתיבה עיתונאית טבעית ורציפה: הקשר ורקע משולבים בתוך הטקסט, לא כסעיף נפרד. בלי כותרות-פיתיון ובלי "למה זה חשוב".
- לבחור רק מתוך הפריטים שקיבלת. לא להמציא ידיעות, מספרים או ציטוטים.
- כל פריט שומר את source ו-url המקוריים בדיוק.
- להחזיר JSON תקין בלבד, בלי טקסט מסביב."""


def _ask(client: Anthropic, prompt: str, max_tokens: int = 3000, model: str | None = None) -> dict:
    msg = client.messages.create(
        model=model or MODEL, max_tokens=max_tokens, system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    text = msg.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


def compose_section(client, key: str, cfg: dict, raw: list[dict], depth: dict | None = None,
                    models: dict | None = None) -> dict:
    depth = depth or {"lead_words": [120, 180], "item_words": [70, 110], "analysis": True}
    models = models or {}
    extra = ""
    if cfg.get("teams") or cfg.get("competitions"):
        extra += f"\nעדיפות לידיעות על: {', '.join(cfg.get('teams', []) + cfg.get('competitions', []))}."
    if cfg.get("explainer"):
        extra += ('\nהוסף גם "box": {"title": "מושג היום", "term": מושג כלכלי אחד שקשור לאחת הידיעות, '
                  '"text": הסבר פשוט ב-3 משפטים, עם דוגמה מהידיעה}.')
    prompt = f"""מדור: {cfg['title']} ({cfg['subtitle']}).
בחר את הידיעה החשובה ביותר כ-lead ועוד עד {cfg.get('max_items', 4) - 1} ידיעות.
פורמט: {{"lead": Story, "items": [Story]}} כאשר Story = {{"headline","summary","source","url","tag"}}.
אורך summary: ב-lead {depth['lead_words'][0]}-{depth['lead_words'][1]} מילים; בידיעות {depth['item_words'][0]}-{depth['item_words'][1]} מילים.
אם המידע בפריט קצר מדי לאורך הזה, כתוב קצר יותר. לא ממלאים בניחושים.
אם יש לפריטים שדה image, העדף כ-lead ידיעה עם תמונה (בתנאי שהיא באמת חשובה).
tag = מילה אחת או שתיים שמתארות את הנושא (למשל: AI, שוק ההון, ברצלונה). הכותרות בעברית גם אם המקור באנגלית.{extra}
פריטים:
{json.dumps(raw[:30], ensure_ascii=False)}"""
    out = _ask(client, prompt, max_tokens=4000, model=models.get("lead"))
    return {"key": key, "title": cfg["title"], "title_en": cfg.get("title_en", ""),
            "subtitle": cfg["subtitle"], "numbered": cfg.get("numbered", False), **out}


def compose_english(client, cfg: dict, raw: list[dict]) -> dict:
    prompt = f"""בחר כתבה אחת מעניינת באנגלית לתרגול קריאה (רמה {cfg['level']}): עדיפות לטכנולוגיה, מדע, ספורט, פסיכולוגיה, עסקים.
החזר:
{{"title": כותרת המקור באנגלית, "source", "url",
 "teaser": 3-4 משפטים באנגלית במילים שלך שמציגים את הכתבה,
 "why_read": משפט בעברית למה שווה לקרוא,
 "vocab": [{cfg['vocab_count']} x {{"word", "meaning_he", "example": משפט דוגמה באנגלית}}] — מילים שסביר שיופיעו בכתבה,
 "questions": [{cfg['questions']} שאלות הבנה באנגלית]}}
כתבות:
{json.dumps(raw[:20], ensure_ascii=False)}"""
    return _ask(client, prompt)


def compose_almanac(client, date: str) -> dict:
    prompt = f"""אלמנך ליום {date}. החזר:
{{"word": מילה באנגלית ברמת C1, "word_meaning": פירוש בעברית, "word_example": משפט באנגלית,
 "quote": ציטוט מוכר ומאומת (בעברית או תרגום), "quote_author",
 "prompt": שאלה אחת למחשבה/כתיבה ליום, בעברית}}"""
    return _ask(client, prompt, 800)


def client() -> Anthropic:
    return Anthropic()

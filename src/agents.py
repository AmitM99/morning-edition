"""The newsroom roles around the writers: the reporter sets the day's agenda, the editor reviews the draft.

Both are `claude -p` calls like the writers (compose.ask): no tools, article text is untrusted input.
"""
import json

from . import compose, telegram

TOPICS = ["ביטחון ומדיניות", "פנים", "בעולם"]  # the front's sub-headings, in print order
SOURCE_WORDS = 1400  # per source: the editor sees what the writer saw, or it cuts facts it cannot find


def channel_signal(s: dict, per_channel: int = 8) -> list[dict]:
    """Most-viewed Telegram posts of the day, as a hint of what is big. Signal only, never a source."""
    out = []  # goes ahead of the feed headlines in the prompt, so it is never cut off
    for h in s.get("telegram", []):
        try:
            posts = telegram.fetch_channel(h, min_chars=80)
        except Exception as exc:
            print(f"[agents] telegram {h}: {exc}")
            continue
        for p in sorted(posts, key=lambda p: p["views"], reverse=True)[:per_channel]:
            out.append({"source": f"טלגרם {h}", "title": p["text"][:200]})
    return out


def report(s: dict, raw: list[dict], signal: list[dict], n: int, model: str,
           covered: list[str] | None = None) -> tuple[list[list[int]], list[str], list[dict]]:
    """The reporter: from a full day of items, up to n stories to write (with their topic, grouped
    after the lead) and the other big headlines."""
    seen = "\n".join(f"- {h}" for h in (covered or [])[:60])
    hints = "\n".join(f"- ({x['source']}) {x['title']}" for x in signal[:100])
    items = "\n".join(f"[{it['id']}] ({it['source']}) {it['title']} — {it.get('summary', '')[:160]}" for it in raw)
    prompt = f"""אתה הכתב של העיתון: אוסף את הידיעות וקובע את סדר היום של עמוד השער.
העיתון מחליף לקורא את הטלגרם ואת מהדורת החדשות, ולכן אסור לפספס את הכותרות הגדולות של היממה האחרונה, בארץ ובעולם.
- בחר {n} סיפורים לכתבות, לפי גודל ההשפעה. הראשון הוא הסיפור הגדול של היום.
- לכל סיפור "topic", אחד מאלה: {", ".join(TOPICS)}. ביטחון ומדיניות = איראן, לבנון, עזה, צבא, יחסי חוץ של ישראל. פנים = ממשלה, כנסת, משפט, חברה, פשיעה. בעולם = אירועים גדולים שאינם על ישראל: מלחמות, מעצמות, בחירות ומשברים, כולל המשך של סיפור גדול עם התפתחות חדשה. פשע או תאונה מקומיים בחו"ל נכנסים רק כשהם ענקיים.
- אחרי הראשון, בדרך כלל 2 סיפורים בכל נושא. אם בנושא אין משהו גדול, לוקחים פחות ממנו ויותר מנושא אחר.
- ביטחון נכנס כשיש התפתחות אמיתית. אם אין, לא מכניסים ידיעה ביטחונית בכוח.
- סימן לסיפור גדול: כמה מקורות ואיתותים מדווחים עליו.
- לכל סיפור: המספרים של כל הפריטים שמכסים אותו (1 עד 3, עדיף ממקורות שונים).
- "also": עד 5 כותרות גדולות נוספות שלא נכנסו, כל אחת משפט אחד במילים שלך, עם מספר הפריט שעליו היא מבוססת. רק דברים גדולים באמת.
{"כבר פורסם ביומיים האחרונים. לבחור שוב רק אם יש התפתחות חדשה:" + chr(10) + seen if seen else ""}

פריטים (מהם בוחרים):
{items}

איתותים (רק כדי לדעת מה גדול; לא לבחור מהם ולא לצטט):
{hints}

החזר: {{"stories": [{{"ids": [מספרים], "topic": ""}}], "also": [{{"text": "", "id": מספר}}]}} לפי סדר חשיבות."""
    out = compose.ask(prompt, model)
    by_id = {it["id"]: it for it in raw}
    rows = [([i for i in st.get("ids", []) if i in by_id][:3], st.get("topic")) for st in out.get("stories", [])]
    rows = [(ids, t if t in TOPICS else TOPICS[-1]) for ids, t in rows if ids][:n]
    rows[1:] = sorted(rows[1:], key=lambda r: TOPICS.index(r[1]))  # the lead stays first
    picks, topics = [r[0] for r in rows], [r[1] for r in rows]
    used = {i for p in picks for i in p}
    also = [{"text": a["text"], "source": by_id[a["id"]]["source"], "url": by_id[a["id"]]["url"]}
            for a in out.get("also", []) if a.get("text") and a.get("id") in by_id and a["id"] not in used]
    return picks, topics, also[:5]


def _draft(ed: dict) -> list[dict]:
    """Every Hebrew item of the edition, with an id the editor can refer to."""
    rows = []
    for s in ed.get("sections", []):
        mat = s.get("material")
        for k, st in enumerate(s.get("stories") or []):
            row = {"id": f"{s['key']}.{k}", "headline": st.get("headline", ""), "body": st.get("body", "")}
            if isinstance(mat, list) and k < len(mat):
                row["material"] = [" ".join(src["text"].split()[:SOURCE_WORDS]) for src in mat[k]["sources"]]
            rows.append(row)
        for g, group in enumerate(s.get("groups") or []):
            for u, upd in enumerate(group.get("updates", [])):
                rows.append({"id": f"{s['key']}.g{g}.{u}", "text": upd.get("text", "")})
        for k, a in enumerate(s.get("also") or []):
            rows.append({"id": f"{s['key']}.also{k}", "text": a.get("text", "")})
    return rows


def apply_edits(ed: dict, out: dict) -> int:
    """Apply the editor's answer. Guarded: it may fix text and remove repeats, never gut a story or the lead."""
    fixes = {f["id"]: f for f in out.get("fixes", []) if isinstance(f, dict) and f.get("id")}
    drop = set(out.get("drop", []))
    changed = 0

    def better(old: str, new, low: float = 0.85, high: float = 1.3) -> str:
        nonlocal changed
        if not isinstance(new, str) or not new.strip() or new == old:
            return old
        if not low * len(old) <= len(new) <= high * len(old) + 20:
            return old
        changed += 1
        return new

    for s in ed.get("sections", []):
        key = s["key"]
        stories = []
        for k, st in enumerate(s.get("stories") or []):
            sid = f"{key}.{k}"
            if sid in fixes:
                st["headline"] = better(st.get("headline", ""), fixes[sid].get("headline"), 0.4, 1.8)
                st["body"] = better(st.get("body", ""), fixes[sid].get("body"))
            if k and sid in drop and len(stories) == k:  # at most one repeat per section
                changed += 1
                continue
            stories.append(st)
        if "stories" in s:
            s["stories"] = stories
        for g, group in enumerate(s.get("groups") or []):
            kept = []
            for u, upd in enumerate(group.get("updates", [])):
                uid = f"{key}.g{g}.{u}"
                if uid in drop:
                    changed += 1
                    continue
                if uid in fixes:
                    upd["text"] = better(upd.get("text", ""), fixes[uid].get("text"))
                kept.append(upd)
            group["updates"] = kept
        if s.get("groups"):
            s["groups"] = [g for g in s["groups"] if g.get("updates")]
        also = []
        for k, a in enumerate(s.get("also") or []):
            aid = f"{key}.also{k}"
            if aid in drop:
                changed += 1
                continue
            if aid in fixes:
                a["text"] = better(a.get("text", ""), fixes[aid].get("text"))
            also.append(a)
        if "also" in s:
            s["also"] = also
    return changed


def edit(ed: dict, model: str) -> None:
    """The editor: one pass over the whole Hebrew paper against its source material."""
    rows = _draft(ed)
    if not rows:
        return
    prompt = f"""אתה העורך של העיתון. לפניך כל הטקסטים בעברית של גיליון היום, ולידם חומר המקור (material) כשיש.
עבור עליהם ותקן:
1. ניסוח: עברית ברורה וטבעית, בלי שגיאות, בלי תרגומית ובלי חזרות בתוך ידיעה. כותרת עד 9 מילים, עניינית.
2. עובדות: מספר, שם, תאריך או ציטוט שלא מופיעים ב-material, להסיר או לתקן לפי ה-material. לא להוסיף עובדות חדשות.
3. כפילויות: אותו סיפור פעמיים בגיליון, למחוק את המופע החלש.
לשנות רק מה שבאמת צריך. לא לקצר ולא לתמצת: ידיעה מתוקנת נשארת באותו אורך, ופסקאות מופרדות ב-\\n\\n.
החזר: {{"fixes": [{{"id": "", "headline": "", "body": "", "text": ""}}], "drop": ["id"]}}
ב-fixes רק פריטים ששינית, ורק השדות שיש בפריט.

{json.dumps(rows, ensure_ascii=False)}"""
    try:
        ed["draft"] = rows and [{k: v for k, v in r.items() if k != "material"} for r in rows]  # kept for auditing
        n = apply_edits(ed, compose.ask(prompt, model, timeout=600, retries=0))
        before = {r["id"]: len(r["body"].split()) for r in rows if "body" in r}
        after = {r["id"]: len(r["body"].split()) for r in _draft(ed) if "body" in r}
        print(f"[agents] editor: {n} changes; words before/after:",
              {i: (w, after.get(i)) for i, w in before.items() if after.get(i) != w})
    except Exception as exc:  # the paper goes out unedited rather than not at all
        print(f"::warning::editor failed, edition goes out unedited: {exc}")

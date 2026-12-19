# Morning Edition

עיתון בוקר אישי בעברית + עמוד אנגלית יומי. נבנה עם Claude Code.

## התחלה מהירה
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.build --mock          # בלי רשת ובלי API, לבדיקת עיצוב
cp .env.example .env                # להוסיף ANTHROPIC_API_KEY
python -m src.build                 # מהדורה אמיתית
```
הפלט נשמר ב-`editions/YYYY-MM-DD/` (HTML + PDF + JSON).

## עבודה עם Claude Code
```bash
claude            # בתיקיית הפרויקט; CLAUDE.md נטען אוטומטית
/edition --mock   # בניית מהדורה ובדיקה
/add-section לה ליגה
/review-edition
```

## מסמכים
- `CLAUDE.md` — הנחיות הפרויקט ל-Claude
- `docs/REFERENCE_VIDEO.md` — ניתוח סרטון הרפרנס
- `docs/PLAN.md` — תוכנית והחלטות פתוחות
- `docs/HOSTING.md` — אחסון והרצה יומית בחינם

## הרצה יומית ב-GitHub Actions
1. ליצור ריפו ולדחוף את הפרויקט.
2. Settings → Secrets → Actions: `ANTHROPIC_API_KEY`.
3. Settings → Pages → Source: **GitHub Actions**.
4. Actions → Daily edition → Run workflow (בדיקה ראשונה).

# Morning Edition

**A personal Hebrew morning newspaper, written by Claude and typeset for a Kindle every day.**

![Python](https://img.shields.io/badge/Python_3.12-3776ab?logo=python&logoColor=white)
![Claude](https://img.shields.io/badge/Claude_Code_(headless)-d97757?logo=anthropic&logoColor=white)
![Jinja2](https://img.shields.io/badge/Jinja2-b41717?logo=jinja&logoColor=white)
![WeasyPrint](https://img.shields.io/badge/WeasyPrint-PDF-333)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088ff?logo=githubactions&logoColor=white)
![GitHub Pages](https://img.shields.io/badge/GitHub_Pages-222?logo=github&logoColor=white)

![Pages from an edition: front page, sports board, English Practice, vocabulary](assets/pages.png)

<sub>Front page shown from the layout sample, with a placeholder photo.</sub>

## The idea

I saw a personal printed newspaper on Instagram and wanted one of my own, in Hebrew and on my Kindle.
I built it with Claude Code and kept adding to it.

A newspaper instead of a feed. A finite paper of about 17 pages and 20 minutes of reading, with a clear last page.
Every morning a pipeline collects news from Israeli and international sources and picks what matters.
Claude rewrites each story in its own words, and the result is typeset as a grayscale PDF sized for a Kindle Paperwhite.

Each edition has:

- **Sections:** front page, tech, economy, sports and "odds & ends". Each opens with one lead story (~230 words, with a QR code to the full article) followed by short items.
- **Sports board:** last and next match plus league tables, taken from structured data rather than written by the model.
- **English Practice:** a 650 to 850 word C1-level article, rewritten from the most useful recent read on AI and technology (research blogs, practitioners' essays, explainers, newspapers), with a Business English toolkit, comprehension questions and an answer key at the back.
- **Before You Go:** an almanac with weather, a word of the day and a closing quote.

Every item names its source, and nothing is invented: when the material is thin, the story is short.

## The newsroom

The paper is put together by separate Claude calls with separate roles:

| Role | What it does |
|---|---|
| Reporter | Reads a full day of Israeli and world news, with Telegram channels as a signal of what is big, and sets the front-page agenda, grouped by topic. |
| Writers | Write each section from the full text of the chosen sources. |
| Editor | Reads the whole Hebrew draft against its source material: wording, unsupported facts, repeated stories. Its changes pass length guards, and if it fails the draft ships unedited. |

## Architecture

```
config/sections.yaml ─▶ fetch.py ─▶ compose.py ─▶ build.py ─▶ render.py ─▶ editions/YYYY-MM-DD/
  sources, lengths,      RSS, full     Claude:        parallel     Jinja2 +       edition.pdf
  models                 text,         selection      sections,    WeasyPrint     edition.html
                         AI blogs,     (Haiku),       vocab log                   edition.json
                         sports JSON   writing (Sonnet)
```

| Decision | Why |
|---|---|
| Headless `claude -p` with `--tools ""` | Article text is untrusted input. The model gets no tools and runs in an empty temp directory with an allow-listed environment, so a prompt injection in a news story has nothing to act on. |
| Two models | A cheaper model picks stories for the inner sections and the English read, and a stronger one reports, writes and edits. Cost stays low without lowering quality where it shows. |
| Typed JSON contract | `src/schema.py` defines what compose must return and what render accepts, so the writer and the layout can change independently. |
| Fail soft, never silently on the front | A dead source or a failed section never stops the edition. The front page is retried, and if it still fails the paper says it is missing. |
| Single-column flowing layout | CSS columns break unpredictably across pages in WeasyPrint. One 11pt column with `@page` running headers prints reliably in Hebrew RTL. |
| No repeats | Each build reads the editions already in the repo: links used in the last 14 days are dropped before selection, and recent headlines are passed to the picker. No extra state file. |
| Respectful fetching | Identified User-Agent and robots.txt respected. Full source texts stay local and are never committed. |

## Daily automation

A GitHub Actions workflow (`.github/workflows/daily-edition.yml`) runs every morning. GitHub's scheduler often starts jobs late, so several runs are scheduled off the hour; the first one builds and the rest stop at once:

1. Installs Python, the Hebrew fonts and the Claude Code CLI.
2. Builds the edition (about 2.5 minutes), unless today's already exists.
3. Commits it to `editions/` and publishes the latest paper and an archive to GitHub Pages.

On the Kindle, one tap downloads `today.pdf` and opens it in KOReader.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.build --mock      # no network and no model: renders sample/mock_edition.json
```

For a real edition, copy `.env.example` to `.env` and set `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) and `GUARDIAN_API_KEY`. Then:

```bash
python -m src.build                       # full edition
python -m src.build --from <edition.json> # re-render an existing edition
python scripts/preview_pages.py editions/<date>/edition.pdf   # page images (pip install -r requirements-dev.txt)
```

On macOS, WeasyPrint needs `brew install pango`.

## Project structure

```
config/      sections, sources, word counts and models (YAML)
src/         fetch → compose → build → render, plus delivery (email-to-Kindle, Telegram)
templates/   Jinja2 newspaper template, print CSS, mastheads
scripts/     source audit, key check, page previews, static site builder
sample/      mock data and sample PDFs for design work
editions/    published daily editions
```

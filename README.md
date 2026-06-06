# AI History Sync → Obsidian

Turn your Claude and ChatGPT conversation exports into a searchable, graph-linked Obsidian knowledge base — with one click.

![Python](https://img.shields.io/badge/Python-3.11+-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green) ![Obsidian](https://img.shields.io/badge/Obsidian-compatible-purple) ![macOS](https://img.shields.io/badge/macOS-12+-black)

---

## What it does

- **Upload** your Claude `Archive.zip` or ChatGPT `conversations.json` export
- **Auto-classifies** every conversation into life domains (Career · Tech, Career · STEM, Routine, Food, Misc…) using keyword matching — zero LLM cost
- **Deduplicates** across uploads so re-exporting never creates duplicate notes
- **Writes Obsidian markdown** with frontmatter, tags, and `[[wikilinks]]` to domain hub nodes
- **Graph-ready**: every note links to `[[Memory Hub]]` and its domain index, creating tight clusters in Obsidian graph view

### Obsidian graph structure

```
AI History/
  _index/
    Memory Hub.md          ← root node, everything links here
    Career · Tech.md
    Career · STEM.md
    Routine · Lifestyle.md
    Food.md
    Misc · Travel.md
    Misc · Reading.md
    Misc · Entertainment.md
    Misc · Finance.md
    Misc · Personal.md
    Misc.md
  claude/
    2025-02-10 · conversation-title.md
  chatgpt/
    2025-06-01 · another-conversation.md
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure your Obsidian vault path

Open `writer.py` and set your vault path:

```python
VAULT = Path.home() / "Documents" / "Obsidian Vault" / "Brain"
```

### 3. Run the web UI

```bash
uvicorn app:app --port 7842
```

Then open [http://localhost:7842](http://localhost:7842)

---

## macOS App (Spotlight-searchable)

Install as a native Mac app — no Electron, no extra tools:

```bash
python install_mac_app.py
```

Then press `Cmd+Space` → type **AI History Sync** → Enter.

The app starts the server and opens the browser automatically. Use the **⏹ Stop Server** button in the UI when done.

> To uninstall: `rm -rf "/Applications/AI History Sync.app"`

---

## How to export your data

### Claude
Settings → **Privacy** → **Export Data** → Download `Archive.zip`

### ChatGPT
Settings → **Data Controls** → **Export Data** → Download, unzip, use `conversations.json`

---

## Domain classification

Conversations are classified by keyword matching across your messages — instant and free:

| Domain | Examples |
|---|---|
| Career · Tech | Python, API, model, deploy, SQL, system design, LeetCode |
| Career · STEM | Physics, calculus, chemistry, theorem, JEE, NEET |
| Routine · Lifestyle | Habit, sleep, workout, meditation, productivity |
| Food | Recipe, nutrition, diet, meal prep, macros |
| Misc · Travel | Trip, flight, visa, itinerary |
| Misc · Reading | Book, philosophy, essay, Stoic |
| Misc · Entertainment | Movie, anime, game, music |
| Misc · Finance | Invest, crypto, budget, tax |
| Misc · Personal | Relationships, emotions, communication |

---

## Project structure

```
ai-history-sync/
  app.py          # FastAPI server + API endpoints
  parser.py       # Claude & ChatGPT export parser + duplicate detection
  classifier.py   # Keyword classifier (Haiku LLM fallback optional)
  writer.py       # Obsidian markdown writer
  scraper.py      # Playwright scraper (for live sync, optional)
  sync.py         # CLI entry point for scraper
  templates/
    index.html    # Web UI
  requirements.txt
```

---

## Tech stack

- **FastAPI** — API server
- **Playwright** — optional live scraping (Claude.ai + ChatGPT)
- **python-slugify** — clean filenames
- **Anthropic SDK** — optional Haiku fallback for ambiguous classifications
- Vanilla JS + Tailwind CDN — zero-build frontend

---

## Roadmap

- [ ] ChatGPT live scraping (Playwright)
- [ ] Auto-sync on schedule (launchd / cron)
- [ ] Re-classify conversations manually from UI
- [ ] Search across synced notes from the app

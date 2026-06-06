"""
Converts scraped conversation dicts into Obsidian markdown notes.
Each note links to [[Memory Hub]] and its domain index node.
"""

import os
import re
from datetime import datetime
from pathlib import Path
from slugify import slugify

VAULT = Path.home() / "Documents" / "Obsidian Vault" / "Brain"
AI_ROOT = VAULT / "AI History"

DOMAIN_LABELS = {
    "career-tech":        "Career · Tech",
    "career-stem":        "Career · STEM",
    "routine-lifestyle":  "Routine · Lifestyle",
    "food":               "Food",
    "misc-travel":        "Misc · Travel",
    "misc-reading":       "Misc · Reading",
    "misc-entertainment": "Misc · Entertainment",
    "misc-finance":       "Misc · Finance",
    "misc-personal":      "Misc · Personal",
    "misc":               "Misc",
}


def _ensure_index_nodes():
    index_dir = AI_ROOT / "_index"
    index_dir.mkdir(parents=True, exist_ok=True)

    hub = index_dir / "Memory Hub.md"
    if not hub.exists():
        hub.write_text(
            "---\ntags: [memory-hub, ai-history]\n---\n\n"
            "# Memory Hub\n\n"
            "Central node for all AI conversation history.\n\n"
            + "\n".join(f"- [[{label}]]" for label in DOMAIN_LABELS.values()),
            encoding="utf-8",
        )

    for slug, label in DOMAIN_LABELS.items():
        node = index_dir / f"{label}.md"
        if not node.exists():
            node.write_text(
                f"---\ntags: [domain-index, {slug}]\n---\n\n"
                f"# {label}\n\n"
                f"[[Memory Hub]]\n",
                encoding="utf-8",
            )


def _safe_filename(platform: str, date_str: str, title: str) -> Path:
    slug = slugify(title, max_length=60, separator="-")
    filename = f"{date_str} · {slug}.md"
    folder = AI_ROOT / platform
    folder.mkdir(parents=True, exist_ok=True)
    return folder / filename


def write_conversation(conv: dict, domain: str, append: bool = False) -> Path:
    """
    conv keys: id, title, platform, created_at (ISO), messages [{role, content}]
    Returns path of written file.
    """
    _ensure_index_nodes()

    platform = conv["platform"]          # "claude" or "chatgpt"
    created = conv.get("created_at", "")
    try:
        date_str = datetime.fromisoformat(created).strftime("%Y-%m-%d")
    except Exception:
        date_str = datetime.now().strftime("%Y-%m-%d")

    domain_label = DOMAIN_LABELS.get(domain, "Misc")
    path = _safe_filename(platform, date_str, conv["title"])

    messages_md = "\n\n".join(
        f"**{'You' if m['role'] == 'user' else platform.capitalize()}**: {m['content'].strip()}"
        for m in conv.get("messages", [])
    )

    if append and path.exists():
        existing = path.read_text(encoding="utf-8")
        separator = f"\n\n---\n\n## Continuation — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        path.write_text(existing + separator + messages_md, encoding="utf-8")
        return path

    note = (
        f"---\n"
        f"id: {conv['id']}\n"
        f"platform: {platform}\n"
        f"domain: {domain}\n"
        f"date: {date_str}\n"
        f"tags: [ai-history, {platform}, {domain}]\n"
        f"---\n\n"
        f"# {conv['title']}\n\n"
        f"[[Memory Hub]] | [[{domain_label}]]\n\n"
        f"---\n\n"
        f"{messages_md}\n"
    )
    path.write_text(note, encoding="utf-8")
    return path

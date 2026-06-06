#!/usr/bin/env python3
"""
AI History Sync — Claude.ai + ChatGPT → Obsidian
Usage:
  python sync.py                  # sync new conversations
  python sync.py --backfill       # force re-sync everything (ignores state)
  python sync.py --discover       # dump raw DOM for debugging, no writes
  python sync.py --platform=claude    # only Claude
  python sync.py --platform=chatgpt   # only ChatGPT
"""

import asyncio
import argparse
import sys
from pathlib import Path

from scraper import scrape_claude, scrape_chatgpt, load_state, save_state, STATE_FILE
from classifier import classify_with_llm_fallback
from writer import write_conversation


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--backfill", action="store_true", help="Ignore state, sync all history")
    p.add_argument("--discover", action="store_true", help="Dump DOM snapshots only, no writes")
    p.add_argument("--platform", choices=["claude", "chatgpt"], help="Sync one platform only")
    return p.parse_args()


async def main():
    args = parse_args()

    if args.backfill:
        print("Backfill mode: clearing state, will sync all history.")
        save_state({"claude": [], "chatgpt": []})

    platforms = [args.platform] if args.platform else ["claude", "chatgpt"]
    all_conversations = []

    if "claude" in platforms:
        print("\n── Scraping Claude.ai ──────────────────────────")
        convs = await scrape_claude(discover=args.discover)
        all_conversations.extend(convs)

    if "chatgpt" in platforms:
        print("\n── Scraping ChatGPT ────────────────────────────")
        convs = await scrape_chatgpt(discover=args.discover)
        all_conversations.extend(convs)

    if args.discover:
        print("\nDiscover mode complete. Check discover_claude.html / discover_chatgpt.html")
        return

    if not all_conversations:
        print("\nNo new conversations to sync.")
        return

    print(f"\n── Classifying {len(all_conversations)} conversations ──────────────")
    written = []
    for conv in all_conversations:
        summary = " ".join(m["content"][:200] for m in conv["messages"][:3])
        domain = classify_with_llm_fallback(conv["title"], summary)
        path = write_conversation(conv, domain)
        written.append((conv["platform"], conv["title"], domain, path))
        print(f"  [{conv['platform']:8}] {domain:25} → {path.name}")

    print(f"\n✓ Synced {len(written)} conversations to Obsidian.")
    print(f"  Vault: ~/Documents/Obsidian Vault/Brain/AI History/")


if __name__ == "__main__":
    asyncio.run(main())

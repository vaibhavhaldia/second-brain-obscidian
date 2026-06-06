"""
Playwright scraper for Claude.ai and ChatGPT.
Uses existing Chrome Profile 2 — no passwords stored.
Run with --discover to dump DOM snapshots for debugging.
"""

import json
import time
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright, Page, BrowserContext

CHROME_PROFILE = Path.home() / "Library/Application Support/Google/Chrome"
PROFILE_DIR = "Profile 2"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

STATE_FILE = Path(__file__).parent / "state.json"


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"claude": [], "chatgpt": []}


def save_state(state: dict):
    STATE_FILE.write_text(json.dumps(state, indent=2))


async def _new_context(playwright, headless: bool = False) -> tuple:
    browser = await playwright.chromium.launch_persistent_context(
        user_data_dir=str(CHROME_PROFILE / PROFILE_DIR),
        executable_path=CHROME_BIN,
        headless=headless,
        args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
        ],
        ignore_default_args=["--enable-automation"],
    )
    return browser, browser


# ─── Claude.ai ───────────────────────────────────────────────────────────────

async def scrape_claude(discover: bool = False) -> list[dict]:
    synced_ids = load_state().get("claude", [])
    conversations = []

    async with async_playwright() as p:
        ctx, _ = await _new_context(p)
        page: Page = await ctx.new_page()

        await page.goto("https://claude.ai/", wait_until="domcontentloaded", timeout=60000)
        await _wait_past_challenge(page, "claude.ai")
        await _ensure_logged_in(page, "claude.ai", check_selector="a[href*='/chat/'], [data-testid*='conversation'], nav")

        if discover:
            # Wait for sidebar/conversation list to render
            try:
                await page.wait_for_selector("nav, aside, [class*='sidebar'], a[href*='/chat/']", timeout=20000)
            except Exception:
                print("  (sidebar selector timed out, snapshotting anyway)")
            await page.wait_for_timeout(3000)
            Path("discover_claude.html").write_text(await page.content(), encoding="utf-8")
            print(f"Saved discover_claude.html ({len(await page.content())} bytes)")
            await ctx.close()
            return []

        # Collect conversation links from sidebar
        conv_links = await _collect_claude_links(page)
        print(f"Claude: found {len(conv_links)} conversations")

        for conv_id, title, url in conv_links:
            if conv_id in synced_ids:
                continue
            try:
                conv = await _scrape_claude_conversation(page, conv_id, title, url)
                if conv:
                    conversations.append(conv)
            except Exception as e:
                print(f"  [skip] claude/{conv_id}: {e}")

        await ctx.close()

    # Update state
    state = load_state()
    state["claude"] = list(set(state["claude"] + [c["id"] for c in conversations]))
    save_state(state)
    return conversations


async def _collect_claude_links(page: Page) -> list[tuple]:
    """Returns list of (id, title, url)."""
    await _scroll_sidebar(page, selector='nav[aria-label*="conversation"], aside, [data-testid*="sidebar"]')

    links = await page.evaluate("""() => {
        const results = [];
        // Claude uses /chat/{uuid} URLs
        document.querySelectorAll('a[href*="/chat/"]').forEach(a => {
            const href = a.href;
            const match = href.match(/\\/chat\\/([a-f0-9-]{36})/);
            if (match) {
                results.push({
                    id: match[1],
                    title: a.innerText.trim() || 'Untitled',
                    url: href
                });
            }
        });
        // Deduplicate by id
        const seen = new Set();
        return results.filter(r => r.id && !seen.has(r.id) && seen.add(r.id));
    }""")

    return [(r["id"], r["title"], r["url"]) for r in links]


async def _scrape_claude_conversation(page: Page, conv_id: str, title: str, url: str) -> dict | None:
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(2000)

    messages = await page.evaluate("""() => {
        const msgs = [];
        // Human turns
        document.querySelectorAll('[data-testid="human-turn"], .human-turn, [class*="human"]').forEach(el => {
            const text = el.innerText.trim();
            if (text) msgs.push({role: 'user', content: text, idx: el.getBoundingClientRect().top});
        });
        // Assistant turns
        document.querySelectorAll('[data-testid="ai-turn"], .ai-turn, [class*="assistant"]').forEach(el => {
            const text = el.innerText.trim();
            if (text) msgs.push({role: 'assistant', content: text, idx: el.getBoundingClientRect().top});
        });
        return msgs.sort((a, b) => a.idx - b.idx).map(m => ({role: m.role, content: m.content}));
    }""")

    if not messages:
        # Fallback: grab all message containers generically
        messages = await page.evaluate("""() => {
            const containers = document.querySelectorAll('[class*="message"], [class*="turn"]');
            const msgs = [];
            containers.forEach((el, i) => {
                const text = el.innerText.trim();
                if (text.length > 10) {
                    msgs.push({role: i % 2 === 0 ? 'user' : 'assistant', content: text});
                }
            });
            return msgs;
        }""")

    created_at = await page.evaluate("""() => {
        const el = document.querySelector('time');
        return el ? el.getAttribute('datetime') : new Date().toISOString();
    }""")

    if not messages:
        return None

    print(f"  ✓ claude/{conv_id}: {len(messages)} messages — {title[:50]}")
    return {
        "id": conv_id,
        "title": title,
        "platform": "claude",
        "created_at": created_at or "",
        "messages": messages,
    }


# ─── ChatGPT ─────────────────────────────────────────────────────────────────

async def scrape_chatgpt(discover: bool = False) -> list[dict]:
    synced_ids = load_state().get("chatgpt", [])
    conversations = []

    async with async_playwright() as p:
        ctx, _ = await _new_context(p)
        page: Page = await ctx.new_page()

        await page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
        await _wait_past_challenge(page, "chatgpt.com")
        await _ensure_logged_in(page, "chatgpt.com", check_selector="a[href*='/c/'], nav, [class*='sidebar']")

        if discover:
            try:
                await page.wait_for_selector("nav, aside, [class*='sidebar'], a[href*='/c/']", timeout=20000)
            except Exception:
                print("  (sidebar selector timed out, snapshotting anyway)")
            await page.wait_for_timeout(3000)
            Path("discover_chatgpt.html").write_text(await page.content(), encoding="utf-8")
            print(f"Saved discover_chatgpt.html ({len(await page.content())} bytes)")
            await ctx.close()
            return []

        conv_links = await _collect_chatgpt_links(page)
        print(f"ChatGPT: found {len(conv_links)} conversations")

        for conv_id, title, url in conv_links:
            if conv_id in synced_ids:
                continue
            try:
                conv = await _scrape_chatgpt_conversation(page, conv_id, title, url)
                if conv:
                    conversations.append(conv)
            except Exception as e:
                print(f"  [skip] chatgpt/{conv_id}: {e}")

        await ctx.close()

    state = load_state()
    state["chatgpt"] = list(set(state["chatgpt"] + [c["id"] for c in conversations]))
    save_state(state)
    return conversations


async def _collect_chatgpt_links(page: Page) -> list[tuple]:
    await _scroll_sidebar(page, selector='nav, [class*="sidebar"], [class*="history"]')

    links = await page.evaluate("""() => {
        const results = [];
        document.querySelectorAll('a[href*="/c/"]').forEach(a => {
            const match = a.href.match(/\\/c\\/([a-f0-9-]{36})/);
            if (match) {
                results.push({
                    id: match[1],
                    title: a.innerText.trim() || 'Untitled',
                    url: a.href
                });
            }
        });
        const seen = new Set();
        return results.filter(r => r.id && !seen.has(r.id) && seen.add(r.id));
    }""")

    return [(r["id"], r["title"], r["url"]) for r in links]


async def _scrape_chatgpt_conversation(page: Page, conv_id: str, title: str, url: str) -> dict | None:
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(2000)

    messages = await page.evaluate("""() => {
        const msgs = [];
        // ChatGPT uses data-message-author-role attribute
        document.querySelectorAll('[data-message-author-role]').forEach(el => {
            const role = el.getAttribute('data-message-author-role');
            const text = el.innerText.trim();
            if (text) msgs.push({role: role === 'user' ? 'user' : 'assistant', content: text});
        });
        if (msgs.length === 0) {
            // Fallback for older layout
            document.querySelectorAll('.text-base').forEach((el, i) => {
                const text = el.innerText.trim();
                if (text.length > 5) {
                    msgs.push({role: i % 2 === 0 ? 'user' : 'assistant', content: text});
                }
            });
        }
        return msgs;
    }""")

    created_at = await page.evaluate("""() => {
        const el = document.querySelector('time');
        return el ? el.getAttribute('datetime') : new Date().toISOString();
    }""")

    if not messages:
        return None

    print(f"  ✓ chatgpt/{conv_id}: {len(messages)} messages — {title[:50]}")
    return {
        "id": conv_id,
        "title": title,
        "platform": "chatgpt",
        "created_at": created_at or "",
        "messages": messages,
    }


# ─── Shared helpers ───────────────────────────────────────────────────────────

async def _ensure_logged_in(page: Page, domain: str, check_selector: str):
    """If not logged in, pause and let the user log in manually. Session is saved to Chrome profile."""
    try:
        await page.wait_for_selector(check_selector, timeout=8000)
        return  # already logged in
    except Exception:
        pass

    print(f"\n  ⚠️  Not logged in to {domain}.")
    print(f"     The browser window is open — please log in manually, then press Enter here.")
    input("     Press Enter once you're logged in > ")
    await page.wait_for_timeout(2000)


async def _wait_past_challenge(page: Page, domain: str, timeout_s: int = 30):
    """Wait for Cloudflare/auth challenge to resolve before proceeding."""
    print(f"  Waiting for {domain} to load...", end="", flush=True)
    for _ in range(timeout_s):
        title = await page.title()
        url = page.url
        if "just a moment" not in title.lower() and "challenge" not in url.lower():
            print(" ready.")
            return
        await page.wait_for_timeout(1000)
        print(".", end="", flush=True)
    print(" (timeout — proceeding anyway)")


async def _scroll_sidebar(page: Page, selector: str):
    """Scroll sidebar to load all conversation history (infinite scroll)."""
    try:
        sidebar = await page.query_selector(selector)
        if not sidebar:
            return
        prev_count = 0
        for _ in range(50):  # max 50 scroll rounds
            count = await page.evaluate(
                "sel => document.querySelectorAll(sel).length",
                'a[href*="/chat/"], a[href*="/c/"]'
            )
            if count == prev_count:
                break
            prev_count = count
            await page.evaluate(
                "sel => { const el = document.querySelector(sel); if(el) el.scrollTop += 2000; }",
                selector
            )
            await page.wait_for_timeout(800)
    except Exception:
        pass

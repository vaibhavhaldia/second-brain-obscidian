"""
AI History Sync — Web UI
Run: uvicorn app:app --reload --port 7842
"""

import json
import asyncio
import os
import signal
from pathlib import Path
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from parser import parse_claude_export, parse_chatgpt_export, detect_duplicates
from classifier import classify, classify_with_llm_fallback
from writer import write_conversation

STATE_FILE = Path(__file__).parent / "state.json"
TEMPLATES = Path(__file__).parent / "templates"

app = FastAPI(title="AI History Sync")


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"claude": [], "chatgpt": [], "hashes": []}


def save_state(state: dict):
    STATE_FILE.write_text(json.dumps(state, indent=2))


@app.post("/api/shutdown")
async def shutdown():
    """Gracefully stop the server."""
    async def _kill():
        await asyncio.sleep(0.3)
        os.kill(os.getpid(), signal.SIGTERM)
    asyncio.create_task(_kill())
    return JSONResponse({"status": "shutting down"})


@app.get("/", response_class=HTMLResponse)
async def index():
    return (TEMPLATES / "index.html").read_text(encoding="utf-8")


@app.get("/api/stats")
async def stats():
    state = load_state()
    return {
        "synced_claude": len(state.get("claude", [])),
        "synced_chatgpt": len(state.get("chatgpt", [])),
        "total_synced": len(state.get("claude", [])) + len(state.get("chatgpt", [])),
    }


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    """Parse uploaded file, classify, detect duplicates. Returns preview — does NOT write yet."""
    content = await file.read()
    fname = file.filename or ""

    tmp = Path(f"/tmp/ai_sync_upload_{fname}")
    tmp.write_bytes(content)

    try:
        if fname.endswith(".zip"):
            conversations = parse_claude_export(tmp)
            platform = "claude"
        elif fname == "conversations.json" or "chatgpt" in fname.lower():
            # Try ChatGPT format first, fall back to Claude
            try:
                conversations = parse_chatgpt_export(tmp)
                if not conversations:
                    raise ValueError("empty")
                platform = "chatgpt"
            except Exception:
                conversations = parse_claude_export(tmp)
                platform = "claude"
        elif fname.endswith(".json"):
            conversations = parse_claude_export(tmp)
            platform = "claude"
        else:
            raise HTTPException(400, "Upload a .zip or .json file from Claude/ChatGPT export")
    finally:
        tmp.unlink(missing_ok=True)

    if not conversations:
        raise HTTPException(422, "No readable conversations found in file")

    state = load_state()
    existing_ids = state.get("claude", []) + state.get("chatgpt", [])
    existing_hashes = state.get("hashes", [])

    new_convs, dupes = detect_duplicates(conversations, existing_ids, existing_hashes)

    # Classify new conversations — keyword only on upload (zero cost, instant)
    classified = []
    for conv in new_convs:
        summary = " ".join(m["content"][:150] for m in conv["messages"][:3])
        domain, _conf = classify(conv["title"], summary)
        classified.append({**conv, "domain": domain, "messages": conv["messages"]})

    # Return preview (trim message content for the UI payload size)
    preview_classified = []
    for c in classified:
        preview_classified.append({
            "id": c["id"],
            "title": c["title"],
            "platform": c["platform"],
            "created_at": c["created_at"],
            "domain": c["domain"],
            "msg_count": c["msg_count"],
            "preview": c["messages"][0]["content"][:120] if c["messages"] else "",
        })

    preview_dupes = []
    for d in dupes:
        preview_dupes.append({
            "id": d["id"],
            "title": d["title"],
            "platform": d["platform"],
            "created_at": d["created_at"],
            "msg_count": d["msg_count"],
        })

    # Cache full classified data server-side for sync step
    _pending_store(classified)

    return JSONResponse({
        "total_parsed": len(conversations),
        "new": len(classified),
        "duplicates": len(dupes),
        "conversations": preview_classified,
        "duplicate_list": preview_dupes,
    })


# In-memory pending store (cleared on sync)
_pending: list[dict] = []


def _pending_store(convs: list[dict]):
    global _pending
    _pending = convs


@app.post("/api/sync")
async def sync(body: dict = None):
    """Write pending conversations to Obsidian. Optional body: {ids: [...]} to sync subset."""
    global _pending
    if not _pending:
        raise HTTPException(400, "No pending conversations. Upload a file first.")

    ids_to_sync = set((body or {}).get("ids") or [c["id"] for c in _pending])
    to_write = [c for c in _pending if c["id"] in ids_to_sync]

    state = load_state()
    written = []
    errors = []

    for conv in to_write:
        try:
            path = write_conversation(conv, conv["domain"])
            platform = conv["platform"]
            state.setdefault(platform, []).append(conv["id"])
            state.setdefault("hashes", []).append(conv["content_hash"])
            written.append({"id": conv["id"], "title": conv["title"], "path": str(path)})
        except Exception as e:
            errors.append({"id": conv["id"], "error": str(e)})

    save_state(state)
    _pending = [c for c in _pending if c["id"] not in ids_to_sync]

    return JSONResponse({
        "synced": len(written),
        "errors": errors,
        "written": written,
    })

"""
Parse Claude and ChatGPT export JSON into a unified conversation format.
Handles: conversations.json, design_chats/*.json, projects/*.json
"""

import json
import re
import zipfile
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Any

_STRIP_TAGS = re.compile(r'<ant(?:Thinking|Artifact)[^>]*>.*?</ant(?:Thinking|Artifact)>', re.DOTALL | re.IGNORECASE)


def _extract_text(msg: dict) -> str:
    """Get text from a message across all Claude export formats."""
    # Top-level text (conversations.json)
    top = (msg.get("text") or "").strip()
    if top:
        return top

    content = msg.get("content")

    # content is a list of blocks (conversations.json content array)
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                t = (block.get("text") or "").strip()
                if t:
                    return t
            elif isinstance(block, str):
                if block.strip():
                    return block.strip()
        return ""

    # content is a dict (design_chats format)
    if isinstance(content, dict):
        # Direct text field
        t = (content.get("text") or content.get("content") or "").strip()
        if isinstance(t, str) and t:
            return t
        # attachments array
        for att in content.get("attachments") or []:
            if isinstance(att, dict):
                t = (att.get("content") or att.get("text") or "").strip()
                if t:
                    return t

    # contentBlocks (assistant in design_chats)
    for block in msg.get("contentBlocks") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            t = (block.get("text") or "").strip()
            if t:
                return t

    # top-level content as plain string
    if isinstance(content, str) and content.strip():
        return content.strip()

    return ""


def _parse_claude_conversation(raw: dict, source: str = "claude") -> dict | None:
    uuid = raw.get("uuid") or raw.get("id", "")
    title = (raw.get("name") or raw.get("title") or "").strip() or "Untitled"
    created_at = raw.get("created_at", "")
    updated_at = raw.get("updated_at", "")

    # Support both conversations.json and design_chats format
    raw_msgs = raw.get("chat_messages") or raw.get("messages") or []
    messages = []
    for m in raw_msgs:
        text = _extract_text(m)
        if not text:
            continue
        sender = m.get("sender") or m.get("role") or "unknown"
        role = "user" if sender in ("human", "user") else "assistant"
        messages.append({"role": role, "content": text})

    if not messages:
        return None

    # Strip internal Claude XML tags from assistant messages
    for m in messages:
        if m["role"] == "assistant":
            m["content"] = _STRIP_TAGS.sub("", m["content"]).strip()

    # Stable content hash for duplicate detection
    content_sig = hashlib.md5(
        "".join(m["content"][:100] for m in messages[:3]).encode()
    ).hexdigest()

    return {
        "id": uuid,
        "title": title,
        "platform": source,
        "created_at": created_at,
        "updated_at": updated_at,
        "messages": messages,
        "msg_count": len(messages),
        "content_hash": content_sig,
    }


def parse_claude_export(path: Path) -> list[dict]:
    """Parse a Claude export ZIP or conversations.json file."""
    conversations = []

    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            for name in names:
                if name.endswith(".json") and "__MACOSX" not in name:
                    try:
                        data = json.loads(zf.read(name))
                    except Exception:
                        continue

                    if isinstance(data, list):
                        # conversations.json
                        for raw in data:
                            conv = _parse_claude_conversation(raw)
                            if conv:
                                conversations.append(conv)
                    elif isinstance(data, dict) and ("chat_messages" in data or "messages" in data):
                        conv = _parse_claude_conversation(data)
                        if conv:
                            conversations.append(conv)

    elif path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for raw in data:
                conv = _parse_claude_conversation(raw)
                if conv:
                    conversations.append(conv)
        elif isinstance(data, dict):
            conv = _parse_claude_conversation(data)
            if conv:
                conversations.append([conv])

    return conversations


def parse_chatgpt_export(path: Path) -> list[dict]:
    """Parse a ChatGPT conversations.json export."""
    conversations = []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return []

    for raw in data:
        uuid = raw.get("id", "")
        title = (raw.get("title") or "").strip() or "Untitled"
        created_at = datetime.fromtimestamp(raw.get("create_time", 0)).isoformat() if raw.get("create_time") else ""
        updated_at = datetime.fromtimestamp(raw.get("update_time", 0)).isoformat() if raw.get("update_time") else ""

        messages = []
        mapping = raw.get("mapping") or {}
        # Build ordered messages from tree structure
        nodes = {k: v for k, v in mapping.items() if v.get("message")}
        ordered = sorted(nodes.values(), key=lambda n: n["message"].get("create_time") or 0)
        for node in ordered:
            msg = node["message"]
            role = msg.get("author", {}).get("role", "")
            if role not in ("user", "assistant"):
                continue
            parts = msg.get("content", {}).get("parts") or []
            text = " ".join(str(p) for p in parts if isinstance(p, str)).strip()
            if text:
                messages.append({"role": role, "content": text})

        if not messages:
            continue

        content_sig = hashlib.md5(
            "".join(m["content"][:100] for m in messages[:3]).encode()
        ).hexdigest()

        conversations.append({
            "id": uuid,
            "title": title,
            "platform": "chatgpt",
            "created_at": created_at,
            "updated_at": updated_at,
            "messages": messages,
            "msg_count": len(messages),
            "content_hash": content_sig,
        })

    return conversations


def detect_duplicates(incoming: list[dict], existing_ids: list[str], existing_hashes: list[str]) -> tuple[list[dict], list[dict]]:
    """
    Returns (new_convs, duplicate_convs).
    Duplicate = same UUID already synced, OR same content hash.
    """
    existing_id_set = set(existing_ids)
    existing_hash_set = set(existing_hashes)
    seen_ids = set()
    seen_hashes = set()

    new_convs = []
    dupes = []

    for conv in incoming:
        cid = conv["id"]
        chash = conv["content_hash"]

        is_dupe = (
            cid in existing_id_set
            or chash in existing_hash_set
            or cid in seen_ids
            or chash in seen_hashes
        )

        if is_dupe:
            dupes.append(conv)
        else:
            new_convs.append(conv)
            seen_ids.add(cid)
            seen_hashes.add(chash)

    return new_convs, dupes

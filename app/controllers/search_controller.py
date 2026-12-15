# -*- coding: utf-8 -*-
"""Search active memories, world book and message history through domain APIs."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.controllers.deps import svc

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("")
def search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=80),
    all_sessions: bool = False,
) -> dict:
    query = q.strip()
    if not query:
        return {"query": "", "memories": [], "world": [], "messages": []}
    service = svc(request)
    memories = service.store.search_memories(query, embed_fn=None, limit=10, touch_hits=False)
    world_hits = service.world.search(query, embed_fn=None, limit=10)
    target_sid = None if all_sessions else service.store.session
    message_rows = service.store.search_messages(query, limit=20, session_id=target_sid)
    titles = {item["id"]: item["title"] for item in service.sessions()["items"]}
    return {
        "query": query,
        "memories": [
            {"id": m["id"], "text": m["text"], "kind": m["kind"], "event_date": m.get("event_date")}
            for m in memories
        ],
        "world": [
            {"id": w["id"], "subject": w["subject"], "content": w["content"], "text": w["content"]}
            for w in world_hits
        ],
        "messages": [
            {
                "session": row["session"],
                "session_title": titles.get(row["session"], row["session"]),
                "seq": int(row["seq"]),
                "role": row["role"],
                "content": row["content"],
                "ts": row["ts"],
            }
            for row in message_rows
        ],
    }

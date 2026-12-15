# -*- coding: utf-8 -*-
"""轻量世界书（WorldStore）：独立 SQLite 表，纯按需召回、平时零存在感。

两条检索路径：
1. `match_entities(text)`：纯本地、零延迟、零 embedding 的精确实体/别名子串触发（仅长度 ≥2 的实体名），
   闲聊完全不触发；
2. `search(query, embed_fn)`：实体/子串精确加权 + 向量余弦相似度混合检索，供按需 `recall_memory` 工具使用。
"""

from __future__ import annotations

import json
import re
import time
from typing import Callable

import numpy as np

from app.log import get
from app.storage.db import Database, pack_vec, unpack_vec

log = get("world")

EmbedFn = Callable[[list[str]], list[list[float]] | None]

_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ALNUM_TOK_RE = re.compile(r"[a-z0-9_]+")
_ASCII_ALNUM_TERM_RE = re.compile(r"^[a-z0-9][a-z0-9._\-\s]*[a-z0-9]$|^[a-z0-9]{2,}$")
_GENERIC_SUBJECTS = frozenset({"设定"})


def _parse_aliases(raw: str | list | None) -> list[str]:
    if isinstance(raw, list):
        items = raw
    else:
        try:
            items = json.loads(raw or "[]")
        except ValueError:
            items = []
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        s = " ".join(str(item or "").split()).strip()[:24]
        if s and s not in out:
            out.append(s)
    return out[:12]


def _default_subject(content: str) -> str:
    clean = " ".join(str(content or "").split()).strip()
    if not clean:
        return "设定"
    for sep in ("：", ":", "，", ",", "。", "、", " "):
        head, found, _ = clean.partition(sep)
        if found and 2 <= len(head) <= 14:
            return head
    return clean[:12]


def _embed_text(subject: str, aliases: list[str], content: str) -> str:
    if aliases:
        return f"{subject}（{'、'.join(aliases)}）：{content}"
    return f"{subject}：{content}"


def _term_in_text(term_low: str, text_low: str) -> bool:
    """对纯 ASCII/字母数字词条强制词边界，防止 'ai' 误命中 'wait'。"""
    if not term_low or not text_low:
        return False
    if _ASCII_ALNUM_TERM_RE.match(term_low):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(term_low)}(?![a-z0-9])", text_low))
    return term_low in text_low


def _lex_terms(text: str) -> set[str]:
    low = str(text or "").lower()
    terms: set[str] = set()
    for tok in _ALNUM_TOK_RE.findall(low):
        if len(tok) >= 2:
            terms.add(tok)
    for seg in _CJK_RUN_RE.findall(low):
        if len(seg) == 1:
            terms.add(seg)
        else:
            for i in range(len(seg) - 1):
                terms.add(seg[i:i + 2])
    return terms


def _lexical_score(q_low: str, text_low: str) -> float:
    if len(q_low) < 2 or not text_low:
        return 0.0
    if q_low in text_low:
        return 0.72
    ws_parts = [p for p in re.split(r"\s+", q_low) if len(p) >= 2]
    ws_score = 0.0
    if len(ws_parts) > 1:
        hits = sum(1 for p in ws_parts if _term_in_text(p, text_low))
        if hits:
            ws_score = 0.45 + 0.27 * (hits / len(ws_parts))

    q_terms = _lex_terms(q_low)
    if not q_terms:
        return ws_score
    t_terms = _lex_terms(text_low)
    if not t_terms:
        return ws_score
    overlap = len(q_terms & t_terms)
    if overlap == 0:
        return ws_score
    coverage = overlap / len(q_terms)
    if coverage >= 0.5 or overlap >= 2:
        ngram_score = min(0.72, 0.35 + 0.37 * coverage)
    else:
        ngram_score = 0.35 * coverage
    return max(ws_score, ngram_score)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape or a.size == 0:
        return 0.0
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class WorldStore:
    """操作 `world_entries` 表的轻量世界书，无运行期外部 JSON 双向同步债务。"""

    def __init__(self, db: Database):
        self.db = db

    def list_entries(self) -> list[dict]:
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, subject, aliases, content, updated_at FROM world_entries ORDER BY id ASC"
            ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "subject": r["subject"],
                "aliases": _parse_aliases(r["aliases"]),
                "content": r["content"],
                "text": r["content"],  # 兼容旧前端读取字段
                "updated_at": float(r["updated_at"]),
            }
            for r in rows
        ]

    @property
    def entries(self) -> list[dict]:
        return self.list_entries()

    def add(self, content: str, *, subject: str = "", aliases: list[str] | None = None,
            embed_fn: EmbedFn | None = None) -> dict:
        clean_content = " ".join(str(content or "").split()).strip()
        if not clean_content:
            raise ValueError("世界书内容不能为空")
        clean_subject = " ".join(str(subject or "").split()).strip()[:32] or _default_subject(clean_content)

        # 预查重复内容以便 aliases=None 时沿用旧别名计算向量（不在 DB 锁内调网络）
        existing_aliases: list[str] = []
        if aliases is None:
            with self.db.lock:
                dup_peek = self.db.conn.execute(
                    "SELECT aliases FROM world_entries WHERE content=? LIMIT 1", (clean_content,)
                ).fetchone()
            if dup_peek:
                existing_aliases = _parse_aliases(dup_peek["aliases"])
        embed_aliases = _parse_aliases(aliases) if aliases is not None else existing_aliases

        vec_blob = None
        if embed_fn is not None:
            try:
                vecs = embed_fn([_embed_text(clean_subject, embed_aliases, clean_content)])
                if vecs and vecs[0]:
                    vec_blob = pack_vec(vecs[0])
            except Exception as exc:
                log.warning("世界书向量计算失败（将以无向量写入）：%s: %s", type(exc).__name__, exc)
                vec_blob = None

        now = time.time()
        with self.db.tx() as con:
            dup = con.execute(
                "SELECT id, aliases FROM world_entries WHERE content=? LIMIT 1", (clean_content,)
            ).fetchone()
            if dup:
                entry_id = int(dup["id"])
                final_aliases = _parse_aliases(dup["aliases"]) if aliases is None else _parse_aliases(aliases)
                con.execute(
                    "UPDATE world_entries SET subject=?, aliases=?, vec=COALESCE(?, vec), updated_at=? WHERE id=?",
                    (clean_subject, json.dumps(final_aliases, ensure_ascii=False), vec_blob, now, entry_id),
                )
            else:
                final_aliases = _parse_aliases(aliases or [])
                cur = con.execute(
                    "INSERT INTO world_entries(subject, aliases, content, vec, updated_at) "
                    "VALUES(?, ?, ?, ?, ?)",
                    (clean_subject, json.dumps(final_aliases, ensure_ascii=False), clean_content, vec_blob, now),
                )
                entry_id = int(cur.lastrowid)
        return {
            "id": entry_id,
            "subject": clean_subject,
            "aliases": final_aliases,
            "content": clean_content,
            "text": clean_content,
            "updated_at": now,
        }

    def update(self, entry_id: int, *, content: str | None = None, subject: str | None = None,
               aliases: list[str] | None = None, embed_fn: EmbedFn | None = None) -> dict:
        with self.db.lock:
            row = self.db.conn.execute(
                "SELECT id, subject, aliases, content, vec FROM world_entries WHERE id=?",
                (int(entry_id),),
            ).fetchone()
        if not row:
            raise KeyError("世界书条目不存在")
        old_aliases = _parse_aliases(row["aliases"])
        new_content = " ".join(str(content).split()).strip() if content is not None else row["content"]
        if not new_content:
            raise ValueError("世界书内容不能为空")
        new_subject = (
            " ".join(str(subject).split()).strip()[:32]
            if subject is not None else row["subject"]
        ) or _default_subject(new_content)
        new_aliases = _parse_aliases(aliases) if aliases is not None else old_aliases

        text_changed = (
            new_content != row["content"]
            or new_subject != row["subject"]
            or new_aliases != old_aliases
        )
        if text_changed:
            # 文本或实体名变更后绝不保留旧向量；重算失败则清 NULL 等待补算
            vec_blob = None
            if embed_fn is not None:
                try:
                    vecs = embed_fn([_embed_text(new_subject, new_aliases, new_content)])
                    if vecs and vecs[0]:
                        vec_blob = pack_vec(vecs[0])
                except Exception as exc:
                    log.warning("世界书更新重算向量失败（已清空旧向量待补算）：%s: %s", type(exc).__name__, exc)
                    vec_blob = None
        else:
            vec_blob = row["vec"]

        now = time.time()
        with self.db.tx() as con:
            con.execute(
                "UPDATE world_entries SET subject=?, aliases=?, content=?, vec=?, updated_at=? WHERE id=?",
                (new_subject, json.dumps(new_aliases, ensure_ascii=False), new_content, vec_blob, now, int(entry_id)),
            )
        return {
            "id": int(entry_id),
            "subject": new_subject,
            "aliases": new_aliases,
            "content": new_content,
            "text": new_content,
            "updated_at": now,
        }

    def remove(self, entry_id: int) -> bool:
        with self.db.tx() as con:
            cur = con.execute("DELETE FROM world_entries WHERE id=?", (int(entry_id),))
            return cur.rowcount > 0

    def match_entities(self, text: str, *, limit: int = 2) -> list[dict]:
        """纯本地零延迟实体精确命中门控：只有用户原话直呼其名/别名（≥2字）才返回。"""
        query = str(text or "").strip().lower()
        if len(query) < 2:
            return []
        hits: list[tuple[int, int, int, int, dict]] = []
        for entry in self.list_entries():
            subj = str(entry["subject"] or "").strip().lower()
            matched_subject = 0
            matched_terms: set[str] = set()
            best_len = 0

            if len(subj) >= 2 and subj not in _GENERIC_SUBJECTS and _term_in_text(subj, query):
                matched_subject = 1
                matched_terms.add(subj)
                best_len = max(best_len, len(subj))

            for alias in entry["aliases"]:
                t = alias.strip().lower()
                if len(t) >= 2 and t not in _GENERIC_SUBJECTS and _term_in_text(t, query):
                    matched_terms.add(t)
                    best_len = max(best_len, len(t))

            if matched_terms:
                hits.append((matched_subject, len(matched_terms), best_len, -int(entry["id"]), entry))

        hits.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
        return [item[4] for item in hits[:max(1, int(limit or 2))]]

    def search(self, query: str, *, embed_fn: EmbedFn | None = None,
               limit: int = 3, threshold: float = 0.50) -> list[dict]:
        """按需混合检索：实体/别名精确加权 + 多词/中文二元组词法召回 + 向量余弦相似度。"""
        q = str(query or "").strip()
        if not q:
            return []
        q_low = q.lower()
        q_vec: np.ndarray | None = None
        if embed_fn is not None:
            try:
                vecs = embed_fn([q])
                if vecs and vecs[0]:
                    q_vec = np.asarray(vecs[0], dtype=np.float32)
            except Exception as exc:
                log.warning("世界书向量检索失败（已降级词法召回）：%s: %s", type(exc).__name__, exc)
                q_vec = None

        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, subject, aliases, content, vec, updated_at FROM world_entries ORDER BY id ASC"
            ).fetchall()

        scored: list[tuple[float, float, float, dict]] = []
        for r in rows:
            subject = str(r["subject"] or "")
            aliases = _parse_aliases(r["aliases"])
            content = str(r["content"] or "")
            terms = [subject, *aliases]

            lexical = 0.0
            if len(q_low) >= 2:
                for term in terms:
                    t = term.strip().lower()
                    if len(t) >= 2 and t not in _GENERIC_SUBJECTS:
                        if _term_in_text(t, q_low) or _term_in_text(q_low, t):
                            lexical = max(lexical, 0.85)
                searchable = f"{subject} {' '.join(aliases)} {content}".lower()
                lexical = max(lexical, _lexical_score(q_low, searchable))

            semantic = 0.0
            if q_vec is not None and r["vec"]:
                v = unpack_vec(r["vec"])
                if v is not None:
                    semantic = _cosine(q_vec, v)

            if semantic > 0.0 and lexical > 0.0:
                score = min(1.0, max(semantic, lexical) + 0.15 * min(semantic, lexical))
            else:
                score = min(1.0, max(semantic, lexical))

            if score >= threshold or lexical >= 0.72:
                scored.append((
                    round(score, 4),
                    lexical,
                    semantic,
                    {
                        "id": int(r["id"]),
                        "subject": subject,
                        "aliases": aliases,
                        "content": content,
                        "score": round(score, 4),
                    },
                ))
        scored.sort(key=lambda item: (-item[0], -item[1], -item[2], item[3]["id"]))
        return [item[3] for item in scored[:max(1, int(limit or 3))]]

    def backfill_vectors(self, embed_fn: EmbedFn, *, batch_size: int = 20) -> int:
        """为缺向量的世界书条目补算向量。"""
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, subject, aliases, content FROM world_entries WHERE vec IS NULL ORDER BY id ASC LIMIT ?",
                (batch_size,),
            ).fetchall()
        if not rows:
            return 0
        texts = [
            _embed_text(str(r["subject"] or ""), _parse_aliases(r["aliases"]), str(r["content"] or ""))
            for r in rows
        ]
        try:
            vecs = embed_fn(texts)
        except Exception as exc:
            log.warning("世界书向量补算失败：%s: %s", type(exc).__name__, exc)
            return 0
        if not vecs or len(vecs) != len(rows):
            return 0
        updated = 0
        with self.db.tx() as con:
            for r, v in zip(rows, vecs):
                blob = pack_vec(v)
                if blob is not None:
                    con.execute("UPDATE world_entries SET vec=? WHERE id=?", (blob, int(r["id"])))
                    updated += 1
        return updated

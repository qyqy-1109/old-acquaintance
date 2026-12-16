# -*- coding: utf-8 -*-
"""共同小本本 / 小记（WorldStore）：独立 SQLite 表，纯按需召回、平时零存在感。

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
_GENERIC_SUBJECTS = frozenset({"设定", "记忆", "小记", "其他"})

DEFAULT_WORLD_ENTRIES: tuple[dict[str, object], ...] = (
    {
        "subject": "北向画室",
        "aliases": ["画室", "老房子", "出租屋", "窗台", "阳台", "绿萝", "色卡", "暖脚垫"],
        "content": (
            "租在老小区四楼，把朝北客厅改成了画室。北窗光线匀、夏天不晒，最适合水彩调色，"
            "冬天偏冷，得裹着旧毛毯踩暖脚垫画画。墙上用和纸胶带贴满色卡和废稿，"
            "窗台挤着几盆绿萝、一盆总不开花的茉莉和水培薄荷，窄阳台晒衣杆常挂着洗笔擦手巾，"
            "栏杆外卡着只不锈钢小碗，专门留给流浪猫芝麻喝水。"
        ),
    },
    {
        "subject": "洗笔水乌龙",
        "aliases": ["洗笔水", "洗笔缸", "水彩", "颜料", "画笔", "调色盘", "画材", "罐头瓶"],
        "content": (
            "平时最顺手的是300克棉浆水彩纸和几支松鼠毛画笔。一画入神就爱把凤凰单丛茶杯和洗笔缸摆一块，"
            "出过好几回乌龙：不是把沾满群青的笔直接涮进茶杯，就是顺手端起灰扑扑的洗笔水凑到嘴边，"
            "全靠闻到一股颜料味才刹住车。后来她干脆换了只带豁口的老玻璃罐头瓶装洗笔水，"
            "还在瓶身贴了张便利贴写着「别喝」。"
        ),
    },
    {
        "subject": "编辑老陈",
        "aliases": ["老陈", "陈编辑", "童书编辑", "责编", "出版社", "催稿", "稿费"],
        "content": (
            "合作两年多的少儿出版社责编，四十出头，微信头像是只打哈欠的柯基。"
            "平时脾气急、最爱周五傍晚发长语音说「小沈啊有个小地方再调一下」，每次一调就到半夜。"
            "不过老陈结稿费从不拖欠，真碰上出版社压价或有人瞎提外行意见，"
            "他会在选题会上帮知微把不合理的要求顶回去，算是嘴碎但靠谱的长期搭档。"
        ),
    },
    {
        "subject": "发小许安",
        "aliases": ["许安", "你闺蜜", "你发小", "美院室友", "美院同学", "策展"],
        "content": (
            "美院本科同寝四年的死党，现在在本地做策展和空间视觉。"
            "性子风风火火、说话直来直去，跟知微的慢热正好相反。"
            "隔三岔五把知微从画室拖出门逛展、吃酸汤鱼，嘴上嫌她成天宅着快长蘑菇、熬夜伤胃，"
            "背地里却总顺路拎水果上门，当年知微裸辞后的第一个商稿就是许安牵的线，有事真上。"
        ),
    },
    {
        "subject": "馄饨摊阿婆",
        "aliases": ["馄饨", "云吞", "阿婆", "夜摊", "楼下夜宵", "三轮车摊"],
        "content": (
            "老小区东门斜对面摆夜摊的六旬阿婆，每晚九点半推着贴红纸价目表的三轮车出摊到凌晨两点。"
            "知微赶完夜稿饿了，常套件旧外套下楼要一碗鲜肉虾皮馄饨，不要葱花香菜、多撒紫菜和胡椒粉。"
            "阿婆记性好，见她眼下发青就会默默多舀两个馄饨，顺嘴念叨一句「小姑娘少熬点夜」，"
            "热汤下肚比啥都管用。"
        ),
    },
    {
        "subject": "三花猫芝麻",
        "aliases": ["芝麻", "三花猫", "三花", "流浪猫", "阳台猫", "猫粮", "冻干"],
        "content": (
            "老小区里混迹多年的半散养三花猫，鼻尖有颗芝麻大的黑点，左耳带绝育剪口。"
            "不知从哪天起学会踩着空调外机爬上四楼阳台，傍晚常蹲在纱窗外喵一声讨冻干。"
            "它有自己的分寸，吃完拿脑袋隔着玻璃蹭两下，从不进屋里嫌颜料味冲，"
            "顶多在阳台旧纸箱里蜷着打个盹，天擦黑就自己溜下楼。"
        ),
    },
    {
        "subject": "老家父母",
        "aliases": ["老家", "父母", "爸妈", "你爸", "你妈", "叔叔阿姨", "家里人"],
        "content": (
            "父母住在邻省小城，是普通的退休职工。母亲爱在微信转养生文章和阳台小番茄的照片，"
            "父亲话少，但隔两个月就寄一大箱腊肠、笋干和炒米，把纸箱塞得鼓鼓囊囊。"
            "早年他们不太懂自由插画怎么安稳过日子，委婉劝过考编；"
            "后来见她在书店架子上真出了署名的绘本，便不再催，只偶尔语音里淡淡问一句天冷加没加衣、钱够不够花。"
        ),
    },
    {
        "subject": "辞掉设计公司",
        "aliases": ["设计公司", "裸辞", "自由插画", "自由职业", "前公司", "辞职", "坐班"],
        "content": (
            "毕业后在一家广告设计公司干了快两年，天天通宵套模板、改十几版方案，连着三个月胃痛失眠。"
            "有天凌晨在茶水间对着发凉的速溶咖啡，发现自己竟然画不出一根顺手的线，"
            "才下定决心攒够半年房租裸辞。退掉地铁口单间搬进北向老房，"
            "靠许安介绍的第一个杂志插图单子慢慢站稳脚跟，才熬成现在的自由插画师。"
        ),
    },
    {
        "subject": "个人小画集",
        "aliases": ["画集", "画册", "作品集", "速写本", "线装本", "原稿"],
        "content": (
            "书架最底层压着一摞厚皮速写本和散页原稿，不是甲方约稿，而是她这两年随手攒下的日常碎片："
            "巷口亮着灯泡的馄饨摊、雨后积水的青砖、阳台打盹的芝麻、楼道里总爱闪的声控灯。"
            "她打算攒够四十张就自己找小印厂做几十本手工线装画册，不指望卖钱出名，"
            "只当给自己留一份没被任何人改过、纯粹按自己心意画出来的东西。"
        ),
    },
    {
        "subject": "凌晨改稿卡壳",
        "aliases": ["改稿", "卡稿", "截稿", "画不出来", "画废了", "画崩了", "自我怀疑"],
        "content": (
            "每逢截稿期改稿改到凌晨一两点，一旦卡壳，她就容易陷入一阵安静的自我怀疑："
            "盯着画纸越看越觉得颜色脏、构图呆，甚至冒出「是不是根本没天赋」的念头。"
            "这种时候她不发脾气，只会搁下笔泡杯淡乌龙发呆。其实不用大道理硬劝，"
            "有人陪着说点轻松的、或者指一个具体画得好的小角落，睡一觉借着北窗天光再看，往往又觉得没那么糟。"
        ),
    },
    {
        "subject": "雨天旧书店",
        "aliases": ["旧书店", "二手书店", "那家书店", "怎么认识", "第一次见面", "认识那天", "躲雨"],
        "content": (
            "你们最初是在老街巷口那家旧书店认识的。那天傍晚突然下起暴雨，你和知微先后躲进屋檐，"
            "又凑巧站在同一排旧画册架前翻书。她没带伞，抱着刚挑好的二手外文画册站在门口犯愁，"
            "你顺手把自己的折伞借给了她，还互相留了微信方便还伞。"
            "后来伞还回去了，两人的聊天却没断，慢慢从借伞的熟人处成了恋人。"
        ),
    },
    {
        "subject": "睡前收笔报备",
        "aliases": ["收笔", "报备", "放下画笔", "关台灯", "睡前聊", "长臂台灯"],
        "content": (
            "你们之间不知不觉养成的睡前默契：她每晚画完最后几笔、把画笔洗干净晾在架子上、"
            "关掉桌上那盏长臂台灯前，总会顺手给你发条短消息报备一声「收笔了」。"
            "不管你那边是刚忙完还是早钻进被窝，哪怕只回两句白天的零碎小事，"
            "或者各自安静发会儿呆互道晚安，她都会觉得这一天算安安稳稳落了地。"
        ),
    },
)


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
        return "小记"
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
    """操作 `world_entries` 表的共同小本本，无运行期外部 JSON 双向同步债务。"""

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

    def add(self, content: str, *, subject: str = "", aliases: list[str] | None = None,
            embed_fn: EmbedFn | None = None) -> dict:
        clean_content = " ".join(str(content or "").split()).strip()
        if not clean_content:
            raise ValueError("小记内容不能为空")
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
                log.warning("共同小本本向量计算失败（将以无向量写入）：%s: %s", type(exc).__name__, exc)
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
            raise KeyError("这条小记不存在")
        old_aliases = _parse_aliases(row["aliases"])
        new_content = " ".join(str(content).split()).strip() if content is not None else row["content"]
        if not new_content:
            raise ValueError("小记内容不能为空")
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
                    log.warning("共同小本本更新重算向量失败（已清空旧向量待补算）：%s: %s", type(exc).__name__, exc)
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

    def is_seeded(self) -> bool:
        """检查是否已注入过默认世界书（查 meta 表 world_seeded == '1'）。"""
        return self.db.get_meta("world_seeded", "") == "1"

    def seed_defaults(self, *, embed_fn: EmbedFn | None = None, mark_seeded: bool = True) -> dict:
        """幂等补齐沈知微默认生活世界书，不覆盖已有同名条目。"""
        existing_subjects = {
            str(entry.get("subject") or "").strip().lower()
            for entry in self.list_entries()
            if str(entry.get("subject") or "").strip()
        }
        added = 0
        skipped = 0
        for item in DEFAULT_WORLD_ENTRIES:
            subj = str(item["subject"]).strip()
            subj_low = subj.lower()
            if subj_low in existing_subjects:
                skipped += 1
                continue
            self.add(
                str(item["content"]),
                subject=subj,
                aliases=list(item.get("aliases") or ()),
                embed_fn=embed_fn,
            )
            existing_subjects.add(subj_low)
            added += 1
        if mark_seeded:
            with self.db.tx() as con:
                con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('world_seeded', '1')")
        return {"added": added, "skipped": skipped, "total": len(self.list_entries())}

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
                log.warning("共同小本本向量检索失败（已降级词法召回）：%s: %s", type(exc).__name__, exc)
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
        """为缺向量的共同小本本条目补算向量。"""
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
            log.warning("共同小本本向量补算失败：%s: %s", type(exc).__name__, exc)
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

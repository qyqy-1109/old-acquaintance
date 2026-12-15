"""跟大模型要 JSON 时的两个通用兜底动作。

在智谱 glm 的推理模型上踩过两次：thinking token 会先吃掉 max_tokens 额度，
于是正文 content 变成空串（内容其实在 reasoning_content 里），或者 JSON 被
截在半截、括号没闭合。user 画像分析、记忆提炼、性格迭代三处都要处理同样
的问题，所以抽到这里共用。
"""

from __future__ import annotations

import json
import re

from openai import BadRequestError

from app.log import get

log = get("llm")

# 被截断的 JSON 常见的几种残缺尾巴，逐个试着补回来
_TAILS = (
    "",
    "}",
    "]}",
    '"}',
    '"]}',
    "}]}",
    '"}]}',
    '"}}',
    "]}}",
    '"]}}',
    "}}",
    "}]}}",
)


def _try_tail_repair(raw: str) -> dict | None:
    """尝试清理悬空尾逗号并补全截断尾巴。"""
    cleaned = re.sub(r",\s*$", "", raw.rstrip())
    no_inner_comma = re.sub(r",\s*([}\]])", r"\1", cleaned)
    variants = [cleaned]
    if no_inner_comma != cleaned:
        variants.append(no_inner_comma)
    for cand in variants:
        for tail in _TAILS:
            try:
                data = json.loads(cand + tail)
            except Exception:
                continue
            if isinstance(data, dict):
                return data
    return None


_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


def _fold_system_into_user(messages: list[dict], *, json_hint: bool = True) -> list[dict]:
    """把 system 消息合入首条 user 消息，兜底兼容会吞掉 role=system 的逆向/中转代理。"""
    sys_parts = [
        str(m.get("content") or "").strip()
        for m in messages
        if m.get("role") == "system" and str(m.get("content") or "").strip()
    ]
    if not sys_parts:
        return [dict(m) for m in messages]
    prefix = "\n\n".join(sys_parts)
    rest = [dict(m) for m in messages if m.get("role") != "system"]
    suffix = "\n\n请严格只输出上述格式的纯 JSON 对象，不要附加任何解释或评论：" if json_hint else ""
    for msg in rest:
        if msg.get("role") == "user":
            body = str(msg.get("content") or "").strip()
            msg["content"] = f"{prefix}\n\n---\n{body}{suffix}" if body else f"{prefix}{suffix}"
            return rest
    return [{"role": "user", "content": f"{prefix}{suffix}"}] + rest


def parse_json(text: str) -> dict | None:
    """从模型回复里抠出第一个 JSON 对象；先剥除 <think> 块，优先 raw_decode，缺尾巴时再补尾修复。"""
    if not text:
        return None
    cleaned_text = _THINK_BLOCK_RE.sub("", str(text))
    stripped = re.sub(r"^```(?:json)?|```$", "", cleaned_text.strip(), flags=re.M).strip()
    first_brace = stripped.find("{")
    if first_brace < 0:
        return None

    decoder = json.JSONDecoder()
    later_match: dict | None = None
    idx = first_brace
    while True:
        pos = stripped.find("{", idx)
        if pos < 0:
            break
        try:
            obj, _ = decoder.raw_decode(stripped, pos)
        except ValueError:
            idx = pos + 1
            continue
        if isinstance(obj, dict):
            if pos == first_brace:
                return obj
            later_match = obj
            break
        idx = pos + 1

    repaired = _try_tail_repair(stripped[first_brace:])
    if repaired is not None:
        return repaired
    return later_match


def strings(data: dict | None, *keys: str, min_len: int = 1) -> list[str]:
    """把 JSON 里的某个数组/单值字段安全地取成字符串列表，去重去空且绝不逐字拆串。"""
    out: list[str] = []
    if not isinstance(data, dict):
        return out
    floor = max(1, int(min_len or 1))
    for key in keys:
        raw = data.get(key)
        if isinstance(raw, (str, dict)):
            raw = [raw]
        if not isinstance(raw, list):
            continue
        for item in raw:
            if item is None or isinstance(item, bool):
                continue
            if isinstance(item, dict):
                val = item.get("text")
                s = str(val).strip() if isinstance(val, str) else ""
            elif isinstance(item, (str, int, float)):
                s = str(item).strip()
            else:
                continue
            if len(s) >= floor and s not in out:
                out.append(s)
    return out


def _unsupported_thinking_error(exc: Exception) -> bool:
    if not isinstance(exc, BadRequestError) or getattr(exc, "status_code", None) != 400:
        return False
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        detail = body.get("error", body)
        if isinstance(detail, dict) and str(detail.get("code")) == "1210":
            return True
    text = f"{body} {exc}".lower()
    return ("thinking" in text
            and any(marker in text for marker in ("not supported", "does not support",
                                                  "unsupported", "不支持")))


def _create(client, model: str, messages: list[dict], temperature: float,
            max_tokens: int, no_think: bool):
    kw = {"extra_body": {"thinking": {"type": "disabled"}}} if no_think else {}
    try:
        return client.chat.completions.create(
            model=model, messages=messages, temperature=temperature,
            max_tokens=max_tokens, **kw)
    except Exception as exc:
        if not no_think or not _unsupported_thinking_error(exc):
            raise
        # glm-5.3 系列「始终思考，不支持关闭」（错误码 1210），退回默认行为重试一次
        return client.chat.completions.create(
            model=model, messages=messages, temperature=temperature,
            max_tokens=max_tokens)


def chat_text(client, model: str, messages: list[dict], temperature: float = 0.7,
              max_tokens: int = 800, no_think: bool = False,
              fold_system: bool = False) -> str:
    """要一段普通文本（不是 JSON）时用这个，比如摘要。失败返回空串，由调用方兜底。"""
    req_messages = _fold_system_into_user(messages, json_hint=False) if fold_system else messages
    try:
        resp = _create(client, model, req_messages, temperature, max_tokens, no_think)
    except Exception as exc:
        log.warning("调用失败：%s: %s", type(exc).__name__, exc)
        return ""
    text = (resp.choices[0].message.content or "") if resp.choices else ""
    return text.strip()


def chat_json(client, model: str, messages: list[dict], temperature: float = 0.2,
              max_tokens: int = 2000, retries: int = 0,
              no_think: bool = False, fold_system: bool = False) -> tuple[dict | None, str]:
    """调一次模型并要求它返回 JSON，返回 (解析结果, 错误说明)。

    结果不为 None 时错误说明是空串；为 None 时错误说明可以直接打给用户看。
    retries：解析失败再试几次。模型偶尔会在 JSON 前后加一段闲话、或者干脆不按格式来，
    重试一次通常就正常了，代价远小于为此丢掉一整轮的记忆。
    no_think：关掉思考链路。后台那些活（提炼、查重、摘要）要的都是「按格式吐一小段 JSON」，
    不需要深度推理，关掉之后快 5～10 倍，也不会再把 max_tokens 吃光导致空回复。
    """
    err = "未知错误"
    has_system = any(m.get("role") == "system" for m in messages)
    for attempt in range(retries + 1):
        req_messages = (
            _fold_system_into_user(messages, json_hint=True)
            if (has_system and (fold_system or attempt > 0))
            else messages
        )
        try:
            resp = _create(client, model, req_messages, temperature, max_tokens, no_think)
        except Exception as exc:
            err = f"调用失败：{type(exc).__name__}: {exc}"
            continue

        text = (resp.choices[0].message.content or "") if resp.choices else ""
        if not text.strip():
            # 推理模型可能把额度都花在思考上了，正文空但有思考内容
            try:
                text = resp.model_dump()["choices"][0]["message"].get("reasoning_content") or ""
            except Exception:
                pass

        data = parse_json(text)
        if data is not None:
            return data, ""
        preview = " ".join(str(text or "").split())[:80]
        err = f"模型返回的不是合法 JSON（片段：{preview}）" if preview else "模型返回空正文"
    return None, err

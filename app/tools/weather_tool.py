# -*- coding: utf-8 -*-
"""按需天气查询工具（get_weather）：零启动轮询、支持任意城市。"""

from __future__ import annotations

from app.tools.base import ToolContext, ToolSpec
from app.tools.location_tool import resolve_user_location
from app.utils import weather


def _safe_int(val: object, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def make_weather_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        city = str(args.get("city") or "").strip()
        days = max(1, min(4, _safe_int(args.get("days"), 2)))
        if not city:
            loc = resolve_user_location(ctx, need_coords=False)
            city = str(loc.get("city") or "").strip()
        if not city:
            return {"ok": False, "error": "不知道要查哪个城市的天气，请先询问用户所在城市。"}
        return weather.query_weather(city, ctx.amap_key, days=days, ttl=ctx.weather_ttl)

    return ToolSpec(
        name="get_weather",
        description="按需查询指定城市（或用户当前城市）的实时天气与未来几天预报。",
        status_label="看看天气…",
        timeout=6.0,
        parameters={
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名（如 成都、杭州、苏州）；省略则使用当前已知城市"},
                "days": {"type": "integer", "description": "预报天数（1~4），默认 2"},
            },
        },
        handler=_handle,
    )

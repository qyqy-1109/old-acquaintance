# -*- coding: utf-8 -*-
"""按需地图地点搜索工具（search_places）：直接搜用户当下想找的真实 POI。"""

from __future__ import annotations

from app.tools.base import ToolContext, ToolSpec
from app.tools.location_tool import resolve_user_location
from app.utils import places


def _safe_int(val: object, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def make_places_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        query = str(args.get("query") or "").strip()
        if not query:
            return {"ok": False, "error": "缺少地点搜索词 query"}
        city = str(args.get("city") or "").strip()
        radius = max(300, min(20000, _safe_int(args.get("radius_m"), places.DEFAULT_RADIUS)))

        # 若未指定外地城市，优先尝试周边坐标搜索
        if not city:
            loc = resolve_user_location(ctx, need_coords=True)
            if loc.get("ok") and loc.get("lat") is not None and loc.get("lon") is not None:
                hits = places.search_around(
                    float(loc["lat"]), float(loc["lon"]), query, ctx.amap_key, radius=radius
                )
                if hits is None:
                    return {"ok": False, "error": "周边地点检索服务暂时不可用，请稍后再试。"}
                return {
                    "ok": True,
                    "mode": "nearby",
                    "city": loc.get("city") or "",
                    "query": query,
                    "places": hits,
                    "count": len(hits),
                }
            city = str(loc.get("city") or "").strip()

        if not city:
            return {"ok": False, "error": "当前未获取位置也未指定城市，无法检索地点，请询问用户在哪个城市。"}

        hits = places.search_city(city, query, ctx.amap_key)
        if hits is None:
            return {"ok": False, "error": "城市地点检索服务暂时不可用，请稍后再试。"}
        return {
            "ok": True,
            "mode": "city",
            "city": city,
            "query": query,
            "places": hits,
            "count": len(hits),
        }

    return ToolSpec(
        name="search_places",
        description="按需检索用户附近或指定城市的真实地点（餐厅、咖啡馆、公园、书店、药店等）。只返回真实查到的 POI。",
        status_label="查一下附近…",
        timeout=7.0,
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要找的地点或类型，如「清淡粤菜」「24小时药店」「安静书店」"},
                "city": {"type": "string", "description": "目标城市名；查用户附近时留空"},
                "radius_m": {"type": "integer", "description": f"周边搜索半径（米），默认 {places.DEFAULT_RADIUS}"},
            },
            "required": ["query"],
        },
        handler=_handle,
    )

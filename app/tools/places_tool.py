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
            return {"ok": False, "reason": "missing_query", "detail": "没写想找什么地方"}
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
                    return {"ok": False, "reason": "places_unavailable", "detail": "附近地点暂时查不到"}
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
            return {"ok": False, "reason": "city_unknown", "detail": "还不知道在哪个城市"}

        hits = places.search_city(city, query, ctx.amap_key)
        if hits is None:
            return {"ok": False, "reason": "places_unavailable", "detail": "地点信息暂时查不到"}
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
        description="找对方附近或某个城市里的真实去处，比如餐厅、咖啡馆、公园、书店、药店。",
        status_label="看了眼附近的好去处…",
        timeout=7.0,
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "想找的地方或类型，比如「清淡粤菜」「24小时药店」「安静书店」"},
                "city": {"type": "string", "description": "想查的城市名；找对方附近时留空"},
                "radius_m": {"type": "integer", "description": f"附近搜索范围（米），默认 {places.DEFAULT_RADIUS}"},
            },
            "required": ["query"],
        },
        handler=_handle,
    )

# -*- coding: utf-8 -*-
"""按需定位工具（get_location）：浏览器授权优先，默认不静默探测、绝不瞎猜。"""

from __future__ import annotations

from app.tools.base import ToolContext, ToolSpec
from app.utils import geo, places, weather


def resolve_user_location(ctx: ToolContext, *, need_coords: bool = False) -> dict:
    """内部辅助：汇总当前请求的可用位置（供 location / weather / places 共用，无副作用）。"""
    loc = ctx.client_location if isinstance(ctx.client_location, dict) else {}
    lat = loc.get("lat")
    lon = loc.get("lon")
    city = str(loc.get("city") or "").strip()

    if lat is not None and lon is not None:
        try:
            f_lat, f_lon = float(lat), float(lon)
            if -90.0 <= f_lat <= 90.0 and -180.0 <= f_lon <= 180.0:
                blat, blon = places.blur_coords(f_lat, f_lon)
                district = ""
                if not city and ctx.amap_key:
                    rev = weather.reverse_geocode(f_lat, f_lon, ctx.amap_key)
                    city = rev.get("city") or ""
                    district = rev.get("district") or ""
                if not need_coords:
                    resolved_city = city or ctx.default_city
                    if resolved_city:
                        return {
                            "ok": True,
                            "city": resolved_city,
                            "source": "browser_geolocation" if city else "configured_city",
                            "precision": "city",
                        }
                else:
                    return {
                        "ok": True,
                        "city": city,
                        "district": district,
                        "lat": blat,
                        "lon": blon,
                        "source": "browser_geolocation",
                        "precision": "approx_500m",
                    }
        except (TypeError, ValueError):
            pass

    if city:
        return {"ok": True, "city": city, "source": "client_city", "precision": "city"}

    if ctx.default_city and not need_coords:
        return {"ok": True, "city": ctx.default_city, "source": "configured_city", "precision": "city"}

    if ctx.geo_local_enabled:
        res = geo.detect_windows(timeout=12)
        if res.get("ok") and res.get("lat") is not None and res.get("lon") is not None:
            blat, blon = places.blur_coords(float(res["lat"]), float(res["lon"]))
            rev_city = ""
            if ctx.amap_key:
                rev_city = weather.reverse_geocode(blat, blon, ctx.amap_key).get("city") or ""
            if not need_coords:
                resolved_city = rev_city or ctx.default_city
                if resolved_city:
                    return {
                        "ok": True,
                        "city": resolved_city,
                        "source": "local_os_geo" if rev_city else "configured_city",
                        "precision": "city",
                    }
            else:
                return {
                    "ok": True,
                    "city": rev_city or ctx.default_city,
                    "lat": blat,
                    "lon": blon,
                    "source": "local_os_geo",
                    "precision": "approx_500m",
                }

    if ctx.default_city:
        return {"ok": True, "city": ctx.default_city, "source": "configured_city", "precision": "city"}

    return {"ok": False, "reason": "unknown", "error": "当前未授权定位且未设置常驻城市，可直接询问用户在哪个城市。"}


def make_location_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        scope = str(args.get("scope") or "city").strip().lower()
        return resolve_user_location(ctx, need_coords=(scope == "nearby"))

    return ToolSpec(
        name="get_location",
        description="按需获取用户当前所在城市或已授权的大致位置（500米精度）。未授权时返回 unknown，不猜测。",
        status_label="确认一下位置…",
        timeout=14.0,
        parameters={
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["city", "nearby"],
                    "description": "city 仅查城市，nearby 需要大致坐标以查周边",
                }
            },
        },
        handler=_handle,
    )

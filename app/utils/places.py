# -*- coding: utf-8 -*-
"""高德地图地点搜索纯工具：只查真实 POI，不含任何偏好猜测或演人话术。

隐私边界：周边搜索前将坐标模糊至 0.005°（≈500m），足够 3km 周边检索而不暴露精确住址。
"""

from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from app.log import get
from app.utils.weather import _scrub_secret, wgs84_to_gcj02

log = get("places")

_AROUND_URL = "https://restapi.amap.com/v3/place/around"
_TEXT_URL = "https://restapi.amap.com/v3/place/text"
MAX_RESULTS = 6
_FETCH_OFFSET = 20
DEFAULT_RADIUS = 3000
DEFAULT_TTL = 1800
_CACHE_MAX = 256
_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict = OrderedDict()

_NON_LEISURE = (
    "公司企业", "培训机构", "政府机构", "工厂", "产业园区", "商务住宅", "地名地址",
)


def blur_coords(lat: float, lon: float, step: float = 0.005) -> tuple[float, float]:
    """把坐标模糊到约 500m 网格，保护精确住址。"""
    return (
        round(round(float(lat) / step) * step, 4),
        round(round(float(lon) / step) * step, 4),
    )


def how_far(meters) -> str:
    """距离转自然口语；无距离返回空串。"""
    try:
        d = float(meters)
    except (TypeError, ValueError):
        return ""
    if d <= 0:
        return ""
    if d < 100:
        return "约百米内"
    if d < 800:
        return "步行几分钟"
    if d < 1500:
        return "步行十来分钟"
    if d < 3000:
        return "两公里左右"
    return f"约 {d / 1000:.1f} 公里"


def _label(raw: str) -> str:
    parts = [p for p in str(raw or "").split(";") if p]
    return "·".join(parts[:3])


def _is_usable_poi(poi: dict, query: str = "") -> bool:
    t = str(poi.get("type") or "")
    # 若用户明确在搜公司/政务/小区等，不做休闲过滤
    if any(k in query for k in ("公司", "政务", "大厅", "小区", "工厂", "写字楼", "园区")):
        return True
    return not any(bad in t for bad in _NON_LEISURE)


def _parse(data: dict, query: str = "", want: int = MAX_RESULTS) -> list[dict]:
    if not isinstance(data, dict) or str(data.get("status")) != "1":
        return []
    out: list[dict] = []
    for poi in (data.get("pois") or []):
        name = str(poi.get("name") or "").strip()
        if not name or not _is_usable_poi(poi, query):
            continue
        try:
            dist = int(float(poi.get("distance") or 0))
        except (TypeError, ValueError):
            dist = 0
        out.append({
            "name": name,
            "type": _label(poi.get("type")),
            "distance_m": dist or None,
            "how_far": how_far(dist),
            "address": str(poi.get("address") or "").strip()[:80],
        })
    out.sort(key=lambda x: x["distance_m"] if x["distance_m"] is not None else 10**9)
    return out[:want]


def _cache_get(store: dict, key, *, now: float, ttl: int) -> list[dict] | None:
    with _CACHE_LOCK:
        hit = store.get(key)
        if hit is None:
            return None
        if ttl and now - hit[0] > ttl:
            store.pop(key, None)
            return None
        if isinstance(store, OrderedDict):
            store.move_to_end(key)
        return list(hit[1])


def _cache_put(store: dict, key, hits: list[dict], *, now: float, ttl: int) -> None:
    with _CACHE_LOCK:
        if ttl:
            expired = [k for k, v in list(store.items()) if now - v[0] > ttl]
            for k in expired:
                store.pop(k, None)
        while len(store) >= _CACHE_MAX:
            if isinstance(store, OrderedDict):
                store.popitem(last=False)
            else:
                store.pop(next(iter(store)))
        store[key] = (now, list(hits))
        if isinstance(store, OrderedDict):
            store.move_to_end(key)


def search_around(lat: float, lon: float, query: str, key: str, *,
                  radius: int = DEFAULT_RADIUS, ttl: int = DEFAULT_TTL,
                  cache: dict | None = None, timeout: int = 6,
                  opener=urllib.request.urlopen) -> list[dict] | None:
    """按模糊坐标 + 关键词查周边真实 POI。网络或接口失败返回 None，无命中返回 []。"""
    kw = (query or "").strip()
    if not kw:
        return []
    if not key:
        return None
    blat, blon = blur_coords(lat, lon)
    store = cache if cache is not None else _CACHE
    ck = ("around", blat, blon, kw, int(radius))
    now = time.time()
    cached = _cache_get(store, ck, now=now, ttl=ttl)
    if cached is not None:
        return cached

    glat, glon = wgs84_to_gcj02(blat, blon)
    q = {
        "key": key,
        "location": f"{round(glon, 5)},{round(glat, 5)}",
        "keywords": kw,
        "radius": str(max(200, min(50000, int(radius or DEFAULT_RADIUS)))),
        "offset": str(_FETCH_OFFSET),
        "page": "1",
        "extensions": "base",
        "output": "JSON",
    }
    url = _AROUND_URL + "?" + urllib.parse.urlencode(q)
    try:
        with opener(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        log.warning("周边搜索失败（%s）：%s: %s", kw, type(exc).__name__, _scrub_secret(exc))
        return None
    if not isinstance(data, dict) or str(data.get("status")) != "1":
        info = data.get("info") if isinstance(data, dict) else "invalid"
        log.warning("周边搜索被拒（%s）：info=%s", kw, _scrub_secret(info))
        return None
    hits = _parse(data, query=kw, want=MAX_RESULTS)
    _cache_put(store, ck, hits, now=now, ttl=ttl)
    return list(hits)


def search_city(city: str, query: str, key: str, *,
                ttl: int = DEFAULT_TTL, cache: dict | None = None,
                timeout: int = 6, opener=urllib.request.urlopen) -> list[dict] | None:
    """按城市 + 关键词查真实 POI（无坐标时使用）。网络或接口失败返回 None，无命中返回 []。"""
    kw = (query or "").strip()
    c = (city or "").strip()
    if not kw or not c:
        return []
    if not key:
        return None
    store = cache if cache is not None else _CACHE
    ck = ("city", c, kw)
    now = time.time()
    cached = _cache_get(store, ck, now=now, ttl=ttl)
    if cached is not None:
        return cached

    q = {
        "key": key,
        "keywords": kw,
        "city": c,
        "offset": str(_FETCH_OFFSET),
        "page": "1",
        "extensions": "base",
        "output": "JSON",
    }
    url = _TEXT_URL + "?" + urllib.parse.urlencode(q)
    try:
        with opener(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        log.warning("城市地点搜索失败（%s/%s）：%s: %s", c, kw, type(exc).__name__, _scrub_secret(exc))
        return None
    if not isinstance(data, dict) or str(data.get("status")) != "1":
        info = data.get("info") if isinstance(data, dict) else "invalid"
        log.warning("城市地点搜索被拒（%s/%s）：info=%s", c, kw, _scrub_secret(info))
        return None
    hits = _parse(data, query=kw, want=MAX_RESULTS)
    _cache_put(store, ck, hits, now=now, ttl=ttl)
    return list(hits)

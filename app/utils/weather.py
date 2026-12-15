# -*- coding: utf-8 -*-
"""高德天气与地理编码纯工具：按需调用 + 城市级缓存 + 动态 adcode 解析。

不主动轮询、不往 prompt 硬塞任何内容；只提供事实数据。
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from app.log import get

log = get("weather")

_WEATHER_URL = "https://restapi.amap.com/v3/weather/weatherInfo"
_DISTRICT_URL = "https://restapi.amap.com/v3/config/district"
_REGEO_URL = "https://restapi.amap.com/v3/geocode/regeo"
_SECRET_KEY_RE = re.compile(r"(key=)[^&\s]+", re.I)

_GCJ_A = 6378245.0
_GCJ_EE = 0.00669342162296594323


def _scrub_secret(text: object) -> str:
    return _SECRET_KEY_RE.sub(r"\1***", str(text or ""))


def _out_of_china(lat: float, lon: float) -> bool:
    return not (0.8293 <= lat <= 55.8271 and 72.004 <= lon <= 137.8347)


def _transform_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def wgs84_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """离线 WGS-84 → GCJ-02（火星坐标）转换，供高德逆地理与周边搜索使用。"""
    f_lat, f_lon = float(lat), float(lon)
    if _out_of_china(f_lat, f_lon):
        return f_lat, f_lon
    dlat = _transform_lat(f_lon - 105.0, f_lat - 35.0)
    dlon = _transform_lon(f_lon - 105.0, f_lat - 35.0)
    radlat = f_lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1.0 - _GCJ_EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_GCJ_A * (1.0 - _GCJ_EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (_GCJ_A / sqrtmagic * math.cos(radlat) * math.pi)
    return f_lat + dlat, f_lon + dlon

CITY_ADCODE = {
    "北京": "110000", "上海": "310000", "天津": "120000", "重庆": "500000",
    "杭州": "330100", "宁波": "330200", "温州": "330300", "嘉兴": "330400",
    "南京": "320100", "苏州": "320500", "无锡": "320200", "徐州": "320300",
    "常州": "320400", "南通": "320600", "扬州": "321000",
    "广州": "440100", "深圳": "440300", "珠海": "440400", "佛山": "440600",
    "东莞": "441900", "中山": "442000", "惠州": "441300",
    "成都": "510100", "绵阳": "510700", "武汉": "420100", "宜昌": "420500",
    "长沙": "430100", "株洲": "430200", "西安": "610100", "咸阳": "610400",
    "郑州": "410100", "洛阳": "410300", "济南": "370100", "青岛": "370200",
    "烟台": "370600", "合肥": "340100", "福州": "350100", "厦门": "350200",
    "泉州": "350500", "南昌": "360100", "沈阳": "210100", "大连": "210200",
    "长春": "220100", "哈尔滨": "230100", "石家庄": "130100", "太原": "140100",
    "呼和浩特": "150100", "兰州": "620100", "西宁": "630100", "银川": "640100",
    "乌鲁木齐": "650100", "拉萨": "540100", "贵阳": "520100", "昆明": "530100",
    "南宁": "450100", "桂林": "450300", "海口": "460100", "三亚": "460200",
    "香港": "810000", "澳门": "820000", "台北": "710000",
}

PROVINCE_TO_CITY = {
    "浙江": "杭州", "江苏": "南京", "广东": "广州", "四川": "成都", "湖北": "武汉",
    "湖南": "长沙", "陕西": "西安", "河南": "郑州", "山东": "济南", "安徽": "合肥",
    "福建": "福州", "江西": "南昌", "辽宁": "沈阳", "吉林": "长春", "黑龙江": "哈尔滨",
    "河北": "石家庄", "山西": "太原", "内蒙古": "呼和浩特", "甘肃": "兰州", "青海": "西宁",
    "宁夏": "银川", "新疆": "乌鲁木齐", "西藏": "拉萨", "贵州": "贵阳", "云南": "昆明",
    "广西": "南宁", "海南": "海口",
}

CITY_EN = {
    "beijing": "北京", "shanghai": "上海", "tianjin": "天津", "chongqing": "重庆",
    "hangzhou": "杭州", "ningbo": "宁波", "wenzhou": "温州", "jiaxing": "嘉兴",
    "nanjing": "南京", "suzhou": "苏州", "wuxi": "无锡", "xuzhou": "徐州",
    "changzhou": "常州", "nantong": "南通", "yangzhou": "扬州",
    "guangzhou": "广州", "shenzhen": "深圳", "zhuhai": "珠海", "foshan": "佛山",
    "dongguan": "东莞", "zhongshan": "中山", "huizhou": "惠州",
    "chengdu": "成都", "mianyang": "绵阳", "wuhan": "武汉", "yichang": "宜昌",
    "changsha": "长沙", "zhuzhou": "株洲", "xian": "西安", "xianyang": "咸阳",
    "zhengzhou": "郑州", "luoyang": "洛阳", "jinan": "济南", "qingdao": "青岛",
    "yantai": "烟台", "hefei": "合肥", "fuzhou": "福州", "xiamen": "厦门",
    "quanzhou": "泉州", "nanchang": "南昌", "shenyang": "沈阳", "dalian": "大连",
    "changchun": "长春", "harbin": "哈尔滨", "shijiazhuang": "石家庄", "taiyuan": "太原",
    "hohhot": "呼和浩特", "lanzhou": "兰州", "xining": "西宁", "yinchuan": "银川",
    "urumqi": "乌鲁木齐", "lhasa": "拉萨", "guiyang": "贵阳", "kunming": "昆明",
    "nanning": "南宁", "guilin": "桂林", "haikou": "海口", "sanya": "三亚",
    "hong kong": "香港", "macau": "澳门", "taipei": "台北",
}

_CITY_SUFFIX = ("特别行政区", "自治区", "自治州", "地区", "城市", "市", "省", "县", "区")

# 内存缓存：adcode 7 天，天气默认 30 分钟；线程安全 + 有界 LRU
_CACHE_MAX = 256
_CACHE_LOCK = threading.Lock()
_ADCODE_CACHE: OrderedDict[str, tuple[float, tuple[str, str]]] = OrderedDict()
_WEATHER_CACHE: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_ADCODE_TTL = 7 * 86400


def _cache_put(store: dict, key, value, *, now: float, ttl: float) -> None:
    if ttl > 0:
        expired = [k for k, v in list(store.items()) if now - v[0] >= ttl]
        for k in expired:
            store.pop(k, None)
    while len(store) >= _CACHE_MAX:
        if isinstance(store, OrderedDict):
            store.popitem(last=False)
        else:
            store.pop(next(iter(store)))
    store[key] = (now, value)
    if isinstance(store, OrderedDict):
        store.move_to_end(key)


def adcode_for(name: str) -> str | None:
    """本地快速表：城市名 / 省份名 / 6 位 adcode → adcode；不在表里返回 None。"""
    s = (name or "").strip()
    if not s:
        return None
    if s.isdigit() and len(s) >= 6:
        return s
    for suffix in _CITY_SUFFIX:
        if s.endswith(suffix) and len(s) > len(suffix):
            s = s[:-len(suffix)]
            break
    if s in CITY_ADCODE:
        return CITY_ADCODE[s]
    if s in PROVINCE_TO_CITY:
        return CITY_ADCODE[PROVINCE_TO_CITY[s]]
    return None


def city_name_for(adcode: str) -> str:
    code = str(adcode or "").strip()
    for city, c in CITY_ADCODE.items():
        if c == code:
            return city
    return code


def resolve_adcode(name: str, key: str, *, timeout: int = 5,
                   opener=urllib.request.urlopen) -> tuple[str | None, str]:
    """解析任意国内城市/区县名 → (adcode, display_name)，先查本地表，再动态查高德并缓存。"""
    raw = (name or "").strip()
    if not raw:
        return None, ""
    local = adcode_for(raw)
    if local:
        return local, city_name_for(local) or raw
    now = time.time()
    with _CACHE_LOCK:
        cached = _ADCODE_CACHE.get(raw)
        if cached and now - cached[0] < _ADCODE_TTL:
            _ADCODE_CACHE.move_to_end(raw)
            return cached[1]
    if not key:
        return None, raw
    qs = urllib.parse.urlencode({
        "key": key, "keywords": raw, "subdistrict": "0", "output": "JSON",
    })
    try:
        with opener(f"{_DISTRICT_URL}?{qs}", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        log.warning("动态解析城市 adcode 失败（%s）：%s", raw, _scrub_secret(exc))
        return None, raw
    if str(data.get("status")) != "1":
        return None, raw
    districts = data.get("districts") or []
    if not districts:
        return None, raw
    first = districts[0]
    code = str(first.get("adcode") or "").strip()
    cname = str(first.get("name") or raw).strip()
    if not code:
        return None, raw
    with _CACHE_LOCK:
        _cache_put(_ADCODE_CACHE, raw, (code, cname), now=now, ttl=_ADCODE_TTL)
    return code, cname


def _match_city(name: str) -> str:
    s = (name or "").strip()
    if not s:
        return ""
    if s in CITY_ADCODE:
        return s
    if adcode_for(s):
        for city in CITY_ADCODE:
            if city in s or s.startswith(city):
                return city
        for prov, city in PROVINCE_TO_CITY.items():
            if prov in s:
                return city
    low = s.lower().replace("city", "").replace("shi", "").strip(" ,")
    if low in CITY_EN:
        return CITY_EN[low]
    for en, city in CITY_EN.items():
        if low == en or low.startswith(en + " "):
            return city
    return s.rstrip("市")


def reverse_geocode(lat: float, lon: float, key: str, timeout: int = 5,
                    opener=urllib.request.urlopen) -> dict:
    """坐标 → 城市。先转 GCJ-02 并只发打码到 0.1°（≈10km）的坐标，不泄露精确住址。"""
    out = {"city": "", "adcode": "", "district": "", "detail": "", "source": "高德逆地理"}
    if not key:
        out["detail"] = "未配置 WB_AMAP_KEY"
        return out
    glat, glon = wgs84_to_gcj02(float(lat), float(lon))
    loc = f"{round(glon, 1)},{round(glat, 1)}"
    url = _REGEO_URL + "?" + urllib.parse.urlencode(
        {"key": key, "location": loc, "extensions": "base", "output": "JSON"})
    try:
        with opener(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        out["detail"] = _scrub_secret(f"{type(exc).__name__}: {exc}")[:120]
        log.warning("逆地理失败：%s", out["detail"])
        return out
    if not isinstance(data, dict) or str(data.get("status")) != "1":
        out["detail"] = f"高德逆地理返回失败（status={data.get('status') if isinstance(data, dict) else 'invalid'}）"
        return out
    comp = ((data.get("regeocode") or {}).get("addressComponent") or {})
    raw_city = comp.get("city")
    if isinstance(raw_city, list) or not raw_city:
        raw_city = comp.get("province") or comp.get("district") or ""
    city = _match_city(str(raw_city))
    adcode = str(comp.get("adcode") or adcode_for(city) or "").strip()
    if not city:
        out["detail"] = "高德未返回可识别的城市"
        return out
    out.update(
        city=city,
        adcode=adcode,
        district=str(comp.get("district") or ""),
        detail=str(comp.get("district") or city),
    )
    return out


def _call_amap_weather(adcode: str, key: str, extensions: str, timeout: int = 5,
                       opener=urllib.request.urlopen) -> dict | None:
    qs = urllib.parse.urlencode({"key": key, "city": adcode, "extensions": extensions})
    with opener(f"{_WEATHER_URL}?{qs}", timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data if str(data.get("status")) == "1" else None


def query_weather(city: str, key: str, *, days: int = 2, ttl: int = 1800,
                  cache: dict | None = None, timeout: int = 5,
                  opener=urllib.request.urlopen) -> dict:
    """按需查询任意城市实况与预报（带内存缓存，实况与预报独立容错降级）。"""
    if not key:
        return {"ok": False, "error": "未配置高德天气密钥（WB_AMAP_KEY）"}
    adcode, display = resolve_adcode(city, key, timeout=timeout, opener=opener)
    if not adcode:
        return {"ok": False, "error": f"无法识别城市「{city}」"}

    store = cache if cache is not None else _WEATHER_CACHE
    eff_ttl = max(60, int(ttl or 1800))
    want_days = max(1, min(4, int(days or 2)))
    now = time.time()
    with _CACHE_LOCK:
        cached = store.get(adcode)
        if cached and now - cached[0] < eff_ttl:
            if isinstance(store, OrderedDict):
                store.move_to_end(adcode)
            data = dict(cached[1])
            data["forecasts"] = (data.get("forecasts") or [])[:want_days]
            data["cached"] = True
            return data

    base: dict = {}
    fc: dict = {}
    base_err: Exception | None = None
    fc_err: Exception | None = None
    try:
        base = _call_amap_weather(adcode, key, "base", timeout=timeout, opener=opener) or {}
    except Exception as exc:
        base_err = exc
        log.warning("高德实况天气请求失败（%s）：%s", city, _scrub_secret(exc))
    try:
        fc = _call_amap_weather(adcode, key, "all", timeout=timeout, opener=opener) or {}
    except Exception as exc:
        fc_err = exc
        log.warning("高德预报天气请求失败（%s）：%s", city, _scrub_secret(exc))

    if base_err is not None and fc_err is not None:
        if cached:
            fallback = dict(cached[1])
            fallback["forecasts"] = (fallback.get("forecasts") or [])[:want_days]
            fallback["stale"] = True
            return fallback
        return {"ok": False, "error": f"天气接口请求失败：{type(base_err).__name__}"}

    lives = base.get("lives") or []
    live = lives[0] if lives else {}
    casts = ((fc.get("forecasts") or [{}])[0].get("casts") or [])
    if not live.get("weather") and not casts:
        return {"ok": False, "error": f"暂未查到「{display}」的天气数据"}

    today = casts[0] if casts else {}
    forecasts = [
        {
            "date": c.get("date"),
            "day_weather": c.get("dayweather"),
            "night_weather": c.get("nightweather"),
            "temp_low": c.get("nighttemp"),
            "temp_high": c.get("daytemp"),
            "wind": f"{c.get('daywind', '')}风 {c.get('daypower', '')}".strip(),
        }
        for c in casts[:4]
    ]
    result = {
        "ok": True,
        "city": (live.get("city") or "").replace("市", "") or display,
        "adcode": adcode,
        "date": today.get("date") or "",
        "weather": live.get("weather") or today.get("dayweather") or "",
        "temperature": live.get("temperature") or today.get("daytemp") or "",
        "humidity": live.get("humidity") or "",
        "wind": (f"{live.get('winddirection', '')}风 {live.get('windpower', '')}".strip()
                 if live.get("winddirection") or live.get("windpower") else ""),
        "reporttime": live.get("reporttime") or fc.get("reporttime") or "",
        "forecasts": forecasts,
        "cached": False,
    }
    with _CACHE_LOCK:
        _cache_put(store, adcode, result, now=now, ttl=eff_ttl)
    out = dict(result)
    out["forecasts"] = forecasts[:want_days]
    return out

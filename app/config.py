"""全局配置：单一真源，所有层只单向依赖这里。

零业务耦合：只负责读取环境变量 / .env / settings.json 与路径管理。
"""

from __future__ import annotations

import math
import os
from typing import Callable
from urllib.parse import unquote

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REAL_ENV_KEYS = frozenset(key for key, value in os.environ.items() if value)
_ENV_FILE = os.path.join(_BASE, ".env")
_ENVFILE_VALUES: dict[str, str] = {}
try:
    from app.utils.envfile import load as _load_env, read as _read_env

    _ENVFILE_VALUES = _read_env(_ENV_FILE)
    _load_env(_ENV_FILE)
except Exception as _exc:
    print(f"[config] .env 加载失败（继续只用环境变量）：{_exc}")

BASE_DIR = _BASE
DATA_DIR = os.environ.get("DATA_DIR") or BASE_DIR
VIEW_DIR = os.path.join(BASE_DIR, "app", "views")
os.makedirs(DATA_DIR, exist_ok=True)


def settings_path() -> str:
    return os.path.join(DATA_DIR, "settings.json")


from app.utils import settings_store as _settings_store  # noqa: E402

_SETTINGS_VALUES: dict[str, str] = _settings_store.load(settings_path())
for _key, _value in _SETTINGS_VALUES.items():
    if _key not in _REAL_ENV_KEYS and _value:
        os.environ[_key] = _value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _env_int(name: str, default: int, *, low: int | None = None, high: int | None = None) -> int:
    raw = os.environ.get(name)
    try:
        val = int(raw) if (raw is not None and raw != "") else default
    except (TypeError, ValueError):
        val = default
    if low is not None:
        val = max(low, val)
    if high is not None:
        val = min(high, val)
    return val


def _env_float(
    name: str,
    default: float,
    *,
    low: float | None = None,
    high: float | None = None,
) -> float:
    raw = os.environ.get(name)
    try:
        val = float(raw) if (raw is not None and raw != "") else default
        if not math.isfinite(val):
            val = default
    except (TypeError, ValueError):
        val = default
    if low is not None:
        val = max(low, val)
    if high is not None:
        val = min(high, val)
    return val


_WINDOWS_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
_WINDOWS_RESERVED_NAMES.update(
    f"{prefix}{number}"
    for prefix in ("COM", "LPT")
    for number in range(1, 10)
)


def validate_user_id(user_id: str) -> str:
    """Validate the portion of a user id that becomes a directory name."""
    if not isinstance(user_id, str):
        raise ValueError("账号需为 1 至 60 个字符，不能包含路径或文件名特殊字符。")
    user_id = user_id.strip()
    try:
        decoded = unquote(user_id, encoding="utf-8", errors="strict")
    except UnicodeDecodeError:
        decoded = user_id
    if (not user_id or len(user_id) > 60 or user_id in (".", "..")
            or user_id.endswith(".")
            or user_id.split(".")[0].upper() in _WINDOWS_RESERVED_NAMES
            or any(char in '/\\:*?"<>|' or ord(char) < 32 for char in user_id)
            or any(char in '/\\' for char in decoded)):
        raise ValueError("账号需为 1 至 60 个字符，不能包含路径或文件名特殊字符。")
    return user_id


def user_data_dir(user_id: str) -> str:
    """每个用户的独立数据目录：`<DATA_DIR>/users/<id>/`。"""
    user_id = validate_user_id(user_id)
    d = os.path.join(DATA_DIR, "users", user_id)
    os.makedirs(d, exist_ok=True)
    return d


# ===== 模型、视觉、语音与感官运行期变量（由 _refresh_runtime_vars 统一初始化与重载）=====
CHAT_NO_THINK_DEFAULT = _settings_store.DEFAULTS["WB_CHAT_NO_THINK"]
MAX_TOKENS = 2048

API_KEY = ""
BASE_URL = ""
EMBED_API_KEY = ""
EMBED_BASE_URL = ""
CHAT_API_KEY = ""
CHAT_BASE_URL = ""
CHAT_NO_THINK = CHAT_NO_THINK_DEFAULT
CHAT_TEMPERATURE = 0.88
CHAT_TOP_P = 0.92
MODEL = ""
EMBED_MODEL = ""
EMBED_DIMENSIONS = 2048
EXTRACT_MODEL = ""
VISION_API_KEY = ""
VISION_BASE_URL = ""
VISION_MODEL = ""
TTS_ENABLED = True
TTS_WS_URL = ""
TTS_API_KEY = ""
TTS_MODEL = ""
TTS_VOICE = ""
AMAP_KEY = ""
AMAP_CITY = ""
AMAP_BASE_URL = ""
GEO_LOCAL_ENABLED = False
SYSTEM_IN_USER = False


def _refresh_runtime_vars() -> None:
    """从当前环境变量与 settings_store.DEFAULTS 刷新所有运行期配置常量。"""
    global API_KEY, BASE_URL, CHAT_API_KEY, CHAT_BASE_URL, CHAT_NO_THINK
    global CHAT_TEMPERATURE, CHAT_TOP_P, SYSTEM_IN_USER
    global EMBED_API_KEY, EMBED_BASE_URL, MODEL, EMBED_MODEL, EMBED_DIMENSIONS, EXTRACT_MODEL
    global VISION_API_KEY, VISION_BASE_URL, VISION_MODEL
    global TTS_ENABLED, TTS_WS_URL, TTS_API_KEY, TTS_MODEL, TTS_VOICE
    global AMAP_KEY, AMAP_CITY, AMAP_BASE_URL, GEO_LOCAL_ENABLED

    defaults = _settings_store.DEFAULTS
    API_KEY = os.environ.get("WB_API_KEY") or os.environ.get("WB_CHAT_API_KEY") or ""
    BASE_URL = (
        os.environ.get("WB_BASE_URL")
        or os.environ.get("WB_CHAT_BASE_URL")
        or defaults["WB_BASE_URL"]
    )
    EMBED_API_KEY = os.environ.get("WB_EMBED_API_KEY") or ""
    EMBED_BASE_URL = os.environ.get("WB_EMBED_BASE_URL") or defaults["WB_EMBED_BASE_URL"]
    CHAT_API_KEY = os.environ.get("WB_CHAT_API_KEY") or ""
    CHAT_BASE_URL = os.environ.get("WB_CHAT_BASE_URL") or BASE_URL
    CHAT_NO_THINK = os.environ.get("WB_CHAT_NO_THINK", defaults["WB_CHAT_NO_THINK"])
    SYSTEM_IN_USER = _env_bool("WB_SYSTEM_IN_USER", defaults["WB_SYSTEM_IN_USER"] != "0")
    CHAT_TEMPERATURE = _env_float("WB_CHAT_TEMPERATURE", 0.88, low=0.0, high=2.0)
    CHAT_TOP_P = _env_float("WB_CHAT_TOP_P", 0.92, low=0.0, high=1.0)
    MODEL = os.environ.get("WB_MODEL") or defaults["WB_MODEL"]
    EMBED_MODEL = os.environ.get("WB_EMBED_MODEL") or defaults["WB_EMBED_MODEL"]
    EMBED_DIMENSIONS = _env_int("WB_EMBED_DIMENSIONS", int(defaults["WB_EMBED_DIMENSIONS"]), low=0)
    EXTRACT_MODEL = os.environ.get("WB_EXTRACT_MODEL") or MODEL
    VISION_API_KEY = os.environ.get("WB_VISION_API_KEY") or ""
    VISION_BASE_URL = os.environ.get("WB_VISION_BASE_URL") or defaults["WB_VISION_BASE_URL"]
    VISION_MODEL = os.environ.get("WB_VISION_MODEL") or defaults["WB_VISION_MODEL"]
    TTS_ENABLED = _env_bool("WB_TTS_ENABLED", defaults["WB_TTS_ENABLED"] != "0")
    TTS_WS_URL = os.environ.get("WB_TTS_WS_URL") or defaults["WB_TTS_WS_URL"]
    TTS_API_KEY = os.environ.get("WB_TTS_API_KEY") or EMBED_API_KEY
    TTS_MODEL = os.environ.get("WB_TTS_MODEL") or defaults["WB_TTS_MODEL"]
    TTS_VOICE = os.environ.get("WB_TTS_VOICE") or defaults["WB_TTS_VOICE"]
    AMAP_KEY = os.environ.get("WB_AMAP_KEY") or ""
    AMAP_CITY = os.environ.get("WB_AMAP_CITY") or defaults["WB_AMAP_CITY"]
    AMAP_BASE_URL = (os.environ.get("WB_AMAP_BASE_URL") or "https://restapi.amap.com/v3").rstrip("/")
    GEO_LOCAL_ENABLED = _env_bool("WB_GEO_LOCAL_ENABLED", defaults["WB_GEO_LOCAL_ENABLED"] != "0")


_refresh_runtime_vars()

# ===== 时间与记忆 =====
INJECT_TIME = True
NO_THINK = True
WINDOW = 10
RECALL_THRESHOLD = 0.50
MAX_CONSTRAINTS = 8
MAX_OPEN_LOOPS = 5
OPEN_LOOP_TTL_DAYS = max(1.0, float(os.environ.get("WB_OPEN_LOOP_TTL_DAYS") or 7))
AUTO_EXTRACT = True
MAX_MEMORIES = 2000
HALF_LIFE_DAYS = 30
SUMMARIZE_EVERY = 6

# ===== 语音合成附加参数 =====
TTS_INSTRUCTION = (
    os.environ.get("WB_TTS_INSTRUCTION")
    or "像亲近的人日常聊天那样自然生动、带点真实语气起伏，不要播音腔或客服腔。"
)
TTS_MAX_CHARS = _env_int("WB_TTS_MAX_CHARS", 300, low=1)
TTS_TIMEOUT = _env_int("WB_TTS_TIMEOUT", 30, low=1)

# ===== 按需感官工具与上传限制 =====
WEATHER_TTL = _env_int("WB_WEATHER_TTL", 1800, low=60)
MAX_AVATAR_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MEDIA_MAX_MB = _env_int("WB_MEDIA_MAX_MB", 50, low=1)
MEDIA_TTL_SEC = _env_int("WB_MEDIA_TTL_SEC", 3600, low=60)
VIDEO_MAX_DURATION_SEC = _env_int("WB_VIDEO_MAX_DURATION_SEC", 600, low=10)
VIDEO_MAX_FRAMES = _env_int("WB_VIDEO_MAX_FRAMES", 6, low=1, high=12)
TOOL_MAX_ROUNDS = _env_int("WB_TOOL_MAX_ROUNDS", 3, low=1, high=5)

# ===== 文件名 =====
MEMORY_DB_NAME = "memory_v2.db"

# ===== 鉴权、配额与 Web =====
AUTH_REQUIRED = _env_bool("WB_AUTH_REQUIRED", False)
HOST = (os.environ.get("HOST") or "127.0.0.1").strip()
PORT = _env_int("PORT", 8765, low=1, high=65535)


def admin_token() -> str:
    return os.environ.get("WB_ADMIN_TOKEN") or ""


def daily_turns() -> int:
    return _env_int("WB_DAILY_TURNS", 300, low=0)


def max_services() -> int:
    return _env_int("WB_MAX_SERVICES", 50, low=1)


def workers() -> int:
    return _env_int("WB_WORKERS", 2, low=0, high=16)


_RELOAD_HOOKS: list[Callable[[], None]] = []


def register_reload_hook(fn: Callable[[], None]) -> None:
    """注册配置重载回调（由上层模块主动注册，保持 config 零向上依赖）。"""
    if fn not in _RELOAD_HOOKS:
        _RELOAD_HOOKS.append(fn)


def keys_ready() -> bool:
    """主对话和 embedding 都可用，才允许真正发起对话。"""
    return bool((CHAT_API_KEY or API_KEY) and EMBED_API_KEY)


def vision_ready() -> bool:
    """独立视觉模型是否配置齐全（支持看图 / 看视频）。"""
    return bool(VISION_API_KEY and VISION_BASE_URL and VISION_MODEL)


def _key_source(key: str) -> str:
    if not os.environ.get(key):
        return "default" if key in _settings_store.DEFAULTS else "missing"
    if key in _REAL_ENV_KEYS:
        return "env"
    if _SETTINGS_VALUES.get(key):
        return "settings"
    if _ENVFILE_VALUES.get(key):
        return "envfile"
    return "missing"


def keys_status() -> dict:
    """给设置页/健康检查用的脱敏状态；绝不返回密钥明文。"""
    values: dict[str, dict] = {}
    for key in _settings_store.KEYS:
        value = os.environ.get(key) or ""
        item = {"set": bool(value), "source": _key_source(key)}
        if key in _settings_store.SECRET_KEYS:
            item["masked"] = _settings_store.mask(value)
        else:
            item["value"] = value
        values[key] = item
    return {
        "ready": keys_ready(),
        "chat_ready": bool(CHAT_API_KEY or API_KEY),
        "embed_ready": bool(EMBED_API_KEY),
        "bg_ready": bool(API_KEY),
        "vision_ready": vision_ready(),
        "amap_ready": bool(AMAP_KEY),
        "tts_ready": bool(TTS_ENABLED and TTS_API_KEY),
        "chat_source": _key_source("WB_CHAT_API_KEY") if CHAT_API_KEY else _key_source("WB_API_KEY"),
        "embed_source": _key_source("WB_EMBED_API_KEY"),
        "bg_source": _key_source("WB_API_KEY") if os.environ.get("WB_API_KEY")
        else _key_source("WB_CHAT_API_KEY"),
        "managed_by_env": sorted(k for k in _settings_store.KEYS if k in _REAL_ENV_KEYS),
        "editable": [k for k in _settings_store.KEYS if k not in _REAL_ENV_KEYS],
        "values": values,
        "defaults": dict(_settings_store.DEFAULTS),
    }


def reload() -> None:
    """Re-read settings.json and refresh all runtime constants."""
    global _SETTINGS_VALUES

    values = _settings_store.load(settings_path())
    for key in _settings_store.KEYS:
        if key in _REAL_ENV_KEYS:
            continue
        if key in _ENVFILE_VALUES:
            os.environ[key] = _ENVFILE_VALUES[key]
        else:
            os.environ.pop(key, None)
    for key, value in values.items():
        if key not in _REAL_ENV_KEYS and value:
            os.environ[key] = value
    _SETTINGS_VALUES = values

    _refresh_runtime_vars()
    for hook in tuple(_RELOAD_HOOKS):
        try:
            hook()
        except Exception:
            pass

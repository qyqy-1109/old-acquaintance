# -*- coding: utf-8 -*-
"""全局日志：统一格式、同时进控制台和日志文件，替代散落的 print。

用法（各模块固定两行）：
    from app.log import get
    log = get("memory")            # 模块名取短的：memory / chat / world / weather …
    log.info("记住 %s 条", n)      # 级别：debug < info < warning < error

格式：2026-09-23 21:04:47 WARNING [memory] 保存失败：…
文件：DATA_DIR/logs/<source>[/<instance>]/app.log，source 为 real / bench / snapshot / test，
每天零点滚动一份（app.log.2026-09-23），默认留 14 天；用 WB_LOG_SOURCE / WB_LOG_INSTANCE 显式覆盖。
——按时间段筛选就是按日期文件翻；按级别/模块筛选直接 grep。

只接管 app.* 命名空间，不碰 uvicorn 自己的日志，两边不会重复。
级别用环境变量 WB_LOG_LEVEL 调（默认 INFO，排查问题时设 DEBUG，不用改代码）。
"""

from __future__ import annotations

import logging
import os
import re
import sys
from logging.handlers import TimedRotatingFileHandler

from app import config

_FORMAT = ("%(asctime)s %(levelname)-7s "
           "[%(log_source)s/%(log_instance)s] [%(name)s] %(message)s")
_DATEFMT = "%Y-%m-%d %H:%M:%S"
_configured = False
_SOURCES = ("real", "bench", "snapshot", "test")


def _safe_token(value: str, default: str = "") -> str:
    token = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value or "").strip())
    return token.strip("_") or default


def infer_source(argv: list[str] | None = None) -> str:
    """没有显式 WB_LOG_SOURCE 时，按启动路径识别来源。

    识别错只影响日志分目录，不影响功能；显式环境变量永远优先。
    """
    explicit = _safe_token(os.environ.get("WB_LOG_SOURCE", ""), "").lower()
    if explicit in _SOURCES:
        return explicit
    joined = " ".join(argv if argv is not None else sys.argv).replace("\\", "/").lower()
    if "_tmptest" in joined or "/snapshot" in joined:
        return "snapshot"
    if "benchmark/" in joined or "run_bench" in joined or "run_persona" in joined:
        return "bench"
    if "tests/" in joined or "unittest" in joined or "pytest" in joined:
        return "test"
    return "real"


def source_name() -> str:
    return infer_source()


def instance_name() -> str:
    return _safe_token(os.environ.get("WB_LOG_INSTANCE", ""), "")


def log_path_for(source: str | None = None, instance: str | None = None,
                 data_dir: str | None = None) -> str:
    """日志文件路径：`<DATA_DIR>/logs/<source>[/<instance>]/app.log`。"""
    source = _safe_token(source or source_name(), "real").lower()
    if source not in _SOURCES:
        source = "real"
    instance = _safe_token(instance if instance is not None else instance_name(), "")
    base = os.path.join(data_dir or config.DATA_DIR, "logs", source)
    if instance:
        base = os.path.join(base, instance)
    return os.path.join(base, "app.log")


def context() -> dict[str, str]:
    return {"source": source_name(), "instance": instance_name() or "-",
            "file": log_path_for()}


class _ContextFilter(logging.Filter):
    def __init__(self, source: str, instance: str):
        super().__init__()
        self.source = source
        self.instance = instance or "-"

    def filter(self, record: logging.LogRecord) -> bool:
        record.log_source = self.source
        record.log_instance = self.instance
        return True


def force_utf8(stream) -> None:
    """把标准流**原地**切成 UTF-8（失败静默）。

    Windows 控制台默认 GBK：中文标点（…）和 ✓ 这类字符会直接抛 UnicodeEncodeError，
    表现是日志乱码、测试"假失败"。**原地**（reconfigure 而不是换对象）是关键——
    logging 的 StreamHandler 装的就是这个流对象，原地改它，已经建好的 handler 也跟着变。
    换环境（如 pytest 的 capture 对象）上可能没有 reconfigure，跳过即可。
    """
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def force_utf8_streams(console=None) -> None:
    """把控制台相关的流**都**切到 UTF-8：日志走 stderr，print 走 stdout，一个都不能漏。

    踩过：只切了日志那条流（console.stream），于是启动横幅、`/mem` 的命令回显
    这类 print 出来的中文照样是乱码——同一个根因的另一半。
    """
    force_utf8(sys.stdout)
    force_utf8(console.stream if console is not None else sys.stderr)


def setup() -> None:
    """配置 app 命名空间的日志。幂等：反复 import / 多次建服务只配一次。"""
    global _configured
    if _configured:
        return
    _configured = True

    root = logging.getLogger("app")
    root.setLevel(os.environ.get("WB_LOG_LEVEL", "INFO").upper())
    root.propagate = False                      # 不再往 root 冒泡，避免重复输出
    fmt = logging.Formatter(_FORMAT, datefmt=_DATEFMT)

    source = source_name()
    instance = instance_name()
    ctx = _ContextFilter(source, instance)

    console = logging.StreamHandler()           # 控制台（stderr，与 uvicorn 同一路）
    force_utf8_streams(console)                 # GBK 控制台：日志与 print 中文都会乱码
    console.setFormatter(fmt)
    console.addFilter(ctx)
    root.addHandler(console)

    path = log_path_for(source, instance)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    keep = int(os.environ.get("WB_LOG_KEEP") or 14)
    filelog = TimedRotatingFileHandler(
        path, when="midnight", backupCount=keep, encoding="utf-8")
    filelog.setFormatter(fmt)
    filelog.addFilter(ctx)
    root.addHandler(filelog)

    # uvicorn 自己的日志（访问记录、ASGI 异常栈）也接进文件——
    # 500 的 traceback 走的是 uvicorn.error，不接的话报障最需要的栈信息反而不在日志里。
    # 注意顺序：uvicorn 的 dictConfig 在加载 app 之前执行，这里加的 handler 不会被覆盖。
    for name in ("uvicorn.error", "uvicorn.access"):
        u = logging.getLogger(name)
        if filelog not in u.handlers:
            u.addHandler(filelog)

    logging.getLogger("app.log").info(
        "日志写入 %s（source=%s，instance=%s）", path, source, instance or "-")


def get(name: str) -> logging.Logger:
    """取某个模块的 logger。name 用短名（"memory"），实际记录为 app.memory。"""
    setup()
    return logging.getLogger(f"app.{name}")

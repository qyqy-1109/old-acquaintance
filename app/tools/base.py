# -*- coding: utf-8 -*-
"""按需工具协议与注册表（ToolRegistry）。

设计目标：
- 每个工具独立声明 schema + 超时 + 状态短语 + 执行函数，互相完全解耦；
- 仅暴露最小 OpenAI Function Calling 子集（无 strict / parallel_tool_calls），最大程度兼容各中转与模型；
- 每次请求传入独立的 `ToolContext`，彻底消灭共享实例状态竞态；
- 并发执行多工具调用，独立超时与异常隔离，绝不拖垮主对话。
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, Callable

from app.log import get

log = get("tools")

# 模块级有界守护线程池：超时后直接返回，不因退出 with 块而阻塞等待卡死线程
_TOOL_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="tool-exec")


@dataclass
class ToolContext:
    """单次对话请求的只读/局部上下文，按请求新建、请求结束即丢弃。"""

    user_id: str = ""
    session_id: str = ""
    client_location: dict[str, Any] | None = None
    default_city: str = ""
    amap_key: str = ""
    weather_ttl: int = 1800
    geo_local_enabled: bool = False
    media_store: Any = None
    vision_call: Callable[[list[dict]], str] | None = None
    embed_fn: Callable[[list[str]], list[list[float]] | None] | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any], ToolContext], dict[str, Any]]
    status_label: str = "正在查询…"
    timeout: float = 8.0

    def openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class ToolCallResult:
    call_id: str
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    elapsed_ms: int
    ok: bool


class ToolRegistry:
    """可插拔按需工具注册中心。"""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def schemas(self) -> list[dict[str, Any]]:
        return [spec.openai_schema() for spec in self._tools.values()]

    def status_label_for(self, name: str) -> str:
        spec = self._tools.get(name)
        return spec.status_label if spec else "正在查询…"

    def execute_one(
        self,
        call_id: str,
        name: str,
        raw_args: str | dict,
        ctx: ToolContext,
        *,
        allowed_tools: set[str] | None = None,
    ) -> ToolCallResult:
        t0 = time.perf_counter()
        if allowed_tools is not None and name not in allowed_tools:
            return ToolCallResult(
                call_id=call_id,
                name=name,
                arguments={},
                result={"ok": False, "reason": "tool_not_allowed", "detail": f"本轮未开放工具：{name}"},
                elapsed_ms=0,
                ok=False,
            )
        spec = self._tools.get(name)
        if spec is None:
            return ToolCallResult(
                call_id=call_id, name=name, arguments={},
                result={"ok": False, "error": f"工具未启用或不存在：{name}"},
                elapsed_ms=0, ok=False,
            )
        if isinstance(raw_args, dict):
            args = raw_args
        else:
            try:
                args = json.loads(raw_args or "{}")
                if not isinstance(args, dict):
                    args = {}
            except ValueError:
                args = {}

        def _run() -> dict[str, Any]:
            out = spec.handler(args, ctx)
            return out if isinstance(out, dict) else {"ok": True, "data": out}

        fut = _TOOL_EXECUTOR.submit(_run)
        timeout_sec = max(0.05, float(spec.timeout))
        try:
            res = fut.result(timeout=timeout_sec)
            ok = bool(res.get("ok", True))
        except FutureTimeout:
            fut.cancel()
            log.warning("工具 %s 超时（%.1fs）", name, spec.timeout)
            label_s = f"{spec.timeout:.0f}" if spec.timeout >= 1.0 else f"{spec.timeout:.1f}"
            res = {"ok": False, "error": f"查询超时（{label_s}s）"}
            ok = False
        except Exception as exc:
            log.warning("工具 %s 执行失败：%s: %s", name, type(exc).__name__, exc)
            res = {"ok": False, "error": f"工具执行失败：{type(exc).__name__}"}
            ok = False

        elapsed = round((time.perf_counter() - t0) * 1000)
        return ToolCallResult(
            call_id=call_id, name=name, arguments=args,
            result=res, elapsed_ms=elapsed, ok=ok,
        )

    def execute_batch(
        self,
        calls: list[dict[str, Any]],
        ctx: ToolContext,
        *,
        allowed_tools: set[str] | None = None,
    ) -> list[ToolCallResult]:
        if not calls:
            return []
        if len(calls) == 1:
            c = calls[0]
            return [
                self.execute_one(
                    str(c.get("id") or "call_0"),
                    str(c.get("name") or ""),
                    c.get("arguments") or "{}",
                    ctx,
                    allowed_tools=allowed_tools,
                )
            ]
        with ThreadPoolExecutor(max_workers=min(4, len(calls)), thread_name_prefix="tool-batch") as pool:
            futs = [
                pool.submit(
                    self.execute_one,
                    str(c.get("id") or f"call_{i}"),
                    str(c.get("name") or ""),
                    c.get("arguments") or "{}",
                    ctx,
                    allowed_tools=allowed_tools,
                )
                for i, c in enumerate(calls)
            ]
            return [f.result() for f in futs]

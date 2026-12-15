"""Web 版入口：启动本地服务，浏览器打开 http://127.0.0.1:8765

默认仅监听 127.0.0.1，可通过环境变量 HOST / PORT 修改监听地址与端口。
传入 --open（双击「启动旧识.bat」时默认开启）会在服务就绪后自动打开浏览器；
若服务已在运行，则直接打开已有页面而不会重复报错。
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from app import config


def _browser_url() -> str:
    host = "127.0.0.1" if config.HOST in ("0.0.0.0", "::", "") else config.HOST
    return f"http://{host}:{config.PORT}"


def _is_healthy(url: str, timeout: float = 0.6) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/healthz", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _open_when_ready(url: str, max_wait_sec: float = 15.0) -> None:
    deadline = time.monotonic() + max_wait_sec
    while time.monotonic() < deadline:
        if _is_healthy(url, timeout=0.5):
            webbrowser.open(url)
            return
        time.sleep(0.25)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动旧识 V2 本地 Web 服务")
    parser.add_argument("--open", action="store_true", help="启动就绪后自动打开浏览器")
    args = parser.parse_args(argv)

    url = _browser_url()
    if args.open and _is_healthy(url):
        print(f"旧识已在运行，正在打开浏览器 → {url}")
        webbrowser.open(url)
        return 0

    print(f"旧识已启动 → {url}（关闭此窗口或按 Ctrl+C 即可停止服务）")
    if args.open:
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()

    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, reload=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

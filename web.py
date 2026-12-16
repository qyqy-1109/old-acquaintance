"""Web 版入口：启动本地服务，浏览器打开 http://127.0.0.1:8765

默认仅监听 127.0.0.1，可通过环境变量 HOST / PORT 修改监听地址与端口。
传入 --open（双击「启动旧识.bat」时默认开启）会在服务就绪后自动打开浏览器；
传入 --lan（双击「启动旧识（手机局域网）.bat」时开启）会监听 0.0.0.0 并默认开启账号密码鉴权，
方便同一 Wi-Fi 下的手机/平板安全访问；若服务已在运行，则直接打开已有页面而不会重复报错。
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn


def _browser_url(host: str, port: int) -> str:
    local_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    return f"http://{local_host}:{port}"


def _is_valid_lan_ip(ip: str) -> bool:
    ip = (ip or "").strip()
    if not ip or ":" in ip:
        return False
    if ip == "0.0.0.0" or ip.startswith("127.") or ip.startswith("169.254."):
        return False
    return True


def _detect_lan_ips() -> list[str]:
    """探测本机可用的局域网 IPv4 地址（去重保序，过滤回环/链路本地/未指定地址）。"""
    ips: list[str] = []
    seen: set[str] = set()

    def _add(ip: str) -> None:
        cleaned = (ip or "").strip()
        if _is_valid_lan_ip(cleaned) and cleaned not in seen:
            seen.add(cleaned)
            ips.append(cleaned)

    for target in (("10.255.255.255", 1), ("8.8.8.8", 80)):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.connect(target)
            _add(sock.getsockname()[0])
        except OSError:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            sockaddr = info[4]
            if sockaddr:
                _add(sockaddr[0])
    except OSError:
        pass

    return ips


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


def _print_lan_banner(local_url: str, port: int, auth_required: bool) -> None:
    lan_ips = _detect_lan_ips()
    print("=" * 60)
    print("旧识 · 手机局域网模式已启动（关闭此窗口或按 Ctrl+C 即可停止服务）")
    print(f"  本机电脑访问：{local_url}")
    if lan_ips:
        for idx, ip in enumerate(lan_ips):
            prefix = "  手机同 Wi-Fi 访问：" if idx == 0 else "                    "
            print(f"{prefix}http://{ip}:{port}")
    else:
        print(
            f"  手机同 Wi-Fi 访问：未自动检测到局域网 IP，"
            f"请运行 ipconfig 查看本机 IPv4 后访问 http://<本机IP>:{port}"
        )
    if auth_required:
        print("  安全保护：已默认开启账号密码登录保护（首次访问创建账号密码即可）")
    else:
        print("  安全提示：当前未开启密码保护（--no-lan-auth），仅建议在信任的家庭内网使用")
    print("  全屏体验：iPhone Safari 点「分享 → 添加到主屏幕」，安卓 Chrome 点菜单「添加到主屏幕」")
    print(f"  连接排查：若手机连不上，请确认同处一个 Wi-Fi 并在 Windows 防火墙放行 TCP 端口 {port}")
    print("=" * 60)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动旧识 V2 本地 Web 服务")
    parser.add_argument("--open", action="store_true", help="启动就绪后自动打开浏览器")
    parser.add_argument("--lan", action="store_true", help="允许同一 Wi-Fi 下的手机/平板访问（监听 0.0.0.0）")
    parser.add_argument(
        "--no-lan-auth",
        action="store_true",
        help="配合 --lan 使用：仅在信任的家庭内网显式跳过自动开启账号密码保护",
    )
    args = parser.parse_args(argv)

    if args.lan:
        env_host = (os.environ.get("HOST") or "").strip()
        if not env_host or env_host == "127.0.0.1":
            os.environ["HOST"] = "0.0.0.0"
        if not args.no_lan_auth and not (os.environ.get("WB_AUTH_REQUIRED") or "").strip():
            os.environ["WB_AUTH_REQUIRED"] = "1"

    from app import config

    url = _browser_url(config.HOST, config.PORT)
    if args.open and _is_healthy(url):
        if args.lan:
            print(f"旧识已在运行，正在打开浏览器 → {url}")
            print("提示：若此前是本机模式启动、手机连不上，请先关闭旧窗口再重新运行局域网启动脚本。")
            for ip in _detect_lan_ips():
                print(f"  手机同 Wi-Fi 访问：http://{ip}:{config.PORT}")
        else:
            print(f"旧识已在运行，正在打开浏览器 → {url}")
        webbrowser.open(url)
        return 0

    if args.lan:
        _print_lan_banner(url, config.PORT, config.AUTH_REQUIRED)
    else:
        print(f"旧识已启动 → {url}（关闭此窗口或按 Ctrl+C 即可停止服务）")

    if args.open:
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()

    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, reload=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""按需视觉与看视频工具（view_image / watch_video），对接独立视觉模型 WB_VISION_*。

支持两种看视频形态：
1. 本地上传短视频（media_id）：若安装 ffmpeg 则均匀抽关键帧（≤6 帧，长边 ≤768px）送视觉模型理解；
2. 公开视频链接（URL，如 B 站 / YouTube / 抖音等）：
   - 先过严格 SSRF 防护（只允许 http/https，解析 DNS 拦截回环/私网/链路本地 IP）；
   - 优先用 yt-dlp 拉取标题、简介、字幕与（≤50MB / ≤10min）片段抽帧送视觉模型；
   - 未安装 yt-dlp 时安全拉取网页 title / description / og:image（若有封面图可送视觉模型），
     绝不编造没看到的画面。
"""

from __future__ import annotations

import base64
import html
import http.client
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app import config
from app.log import get
from app.tools.base import ToolContext, ToolSpec

log = get("media_tool")

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_META_RE = re.compile(r"<meta\s+[^>]*>", re.I)
_ATTR_RE = re.compile(r'([a-zA-Z0-9_:-]+)\s*=\s*["\']([^"\']*)["\']')

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_NAT64_NET = ipaddress.ip_network("64:ff9b::/96")
_BLOCKED_HOSTS = frozenset({
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
})


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return num


def _is_safe_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if not ip.is_global:
        return False
    if (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
        return False
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip in _NAT64_NET:
        return False
    return True


def is_safe_public_url(url: str) -> tuple[bool, str]:
    """严格 SSRF 校验：仅允许公网 http/https，拒绝本机/私网/云元数据/保留地址。"""
    raw = str(url or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, "仅支持 http / https 链接"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False, "缺少有效主机名"
    if (host in _BLOCKED_HOSTS
            or host.endswith(".local")
            or host.endswith(".internal")
            or host.endswith(".localhost")):
        return False, "禁止访问本机或内部主机地址"

    try:
        literal_ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        if not _is_safe_ip(literal_ip):
            return False, "禁止访问内网、云元数据或保留 IP 地址"
        return True, ""

    try:
        infos = socket.getaddrinfo(
            host,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except OSError:
        return False, "无法解析目标域名"
    if not infos:
        return False, "目标域名无可用地址"
    for _, _, _, _, sockaddr in infos:
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, "目标地址格式无效"
        if not _is_safe_ip(ip):
            return False, "禁止访问内网、云元数据或保留 IP 地址"
    return True, ""


def _b64_data_url(path: str, mime: str = "image/jpeg") -> str:
    with open(path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _probe_video_duration(path: str) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-protocol_whitelist", "file",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                path,
            ],
            capture_output=True, text=True, timeout=8,
        )
        val = _safe_float((proc.stdout or "").strip())
        return val if (val is not None and val > 0) else None
    except Exception:
        return None


def _extract_video_frames(path: str, *, max_frames: int) -> tuple[list[str], float | None, str]:
    """使用 ffmpeg 均匀抽取关键帧（JPEG base64 data URLs）。"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return [], None, "视频画面暂时打不开"
    duration = _probe_video_duration(path)
    if duration is not None and duration > config.VIDEO_MAX_DURATION_SEC:
        return [], duration, f"视频太长了（约 {duration:.0f} 秒），超出可查看时长"

    count = max(1, min(int(max_frames or 6), 12))
    fps_expr = f"{count / max(duration, 2.0):.4f}" if duration else "0.5"

    with tempfile.TemporaryDirectory(prefix="oa_frames_") as tmpdir:
        out_tpl = os.path.join(tmpdir, "frame_%02d.jpg")
        cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-protocol_whitelist", "file",
            "-i", path,
            "-an", "-sn", "-dn",
            "-vf", f"fps={fps_expr},scale='min(768,iw)':-2",
            "-vframes", str(count),
            "-q:v", "4",
            out_tpl,
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=20, check=False)
        except subprocess.TimeoutExpired:
            return [], duration, "读取视频画面超时"
        except Exception:
            return [], duration, "视频画面暂时读取失败"

        files = sorted(
            os.path.join(tmpdir, name)
            for name in os.listdir(tmpdir)
            if name.endswith(".jpg")
        )[:count]
        if not files:
            return [], duration, "没能从视频里截到有效画面"
        return [_b64_data_url(p, "image/jpeg") for p in files], duration, ""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """禁止自动跟随重定向，交由调用方逐跳执行 SSRF 校验。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

    def http_error_302(self, req, fp, code, msg, headers):
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _resolve_safe_final_url(
    url: str, max_redirects: int = 3, *, timeout: int = 5
) -> tuple[bool, str]:
    """预检 URL 及其重定向链，逐跳执行 SSRF 校验，阻断 yt-dlp 等外部工具跟随私网/元数据重定向。

    返回 `(True, safe_final_url)` 或 `(False, reason)`。
    """
    current_url = str(url or "").strip()
    safe, why = is_safe_public_url(current_url)
    if not safe:
        return False, why

    opener = urllib.request.build_opener(_NoRedirectHandler)
    base_headers = {"User-Agent": "Mozilla/5.0 (compatible; OldAcquaintance/2.0)"}

    for hop in range(max_redirects + 1):
        req = urllib.request.Request(current_url, headers=base_headers, method="HEAD")
        err_to_handle: urllib.error.HTTPError | None = None
        try:
            with opener.open(req, timeout=timeout):
                return True, current_url
        except urllib.error.HTTPError as err:
            code = getattr(err, "code", 0)
            if code in (403, 405, 501):
                try:
                    err.close()
                except Exception:
                    pass
                range_req = urllib.request.Request(
                    current_url,
                    headers={**base_headers, "Range": "bytes=0-0"},
                    method="GET",
                )
                try:
                    with opener.open(range_req, timeout=timeout):
                        return True, current_url
                except urllib.error.HTTPError as err2:
                    err_to_handle = err2
                except (urllib.error.URLError, OSError, TimeoutError, http.client.HTTPException):
                    return True, current_url
            else:
                err_to_handle = err
        except (urllib.error.URLError, OSError, TimeoutError, http.client.HTTPException):
            return True, current_url

        if err_to_handle is not None:
            code = getattr(err_to_handle, "code", 0)
            err_headers = getattr(err_to_handle, "headers", None)
            try:
                err_to_handle.close()
            except Exception:
                pass
            if code in (301, 302, 303, 307, 308):
                if hop >= max_redirects:
                    return False, "网页重定向次数过多"
                loc = ""
                if err_headers is not None:
                    loc = str(err_headers.get("Location") or err_headers.get("location") or "").strip()
                if not loc:
                    return False, "重定向响应缺少 Location"
                next_url = urllib.parse.urljoin(current_url, loc)
                safe_next, why_next = is_safe_public_url(next_url)
                if not safe_next:
                    return False, f"重定向目标被安全策略拦截：{why_next}"
                current_url = next_url
                continue
            return True, current_url

    return False, "网页重定向次数过多"


def _decode_html(raw: bytes, header_charset: str | None) -> str:
    tried: list[str] = []
    for enc in (header_charset, "utf-8", "gb18030"):
        if not enc:
            continue
        norm = enc.strip().lower()
        if not norm or norm in tried:
            continue
        tried.append(norm)
        try:
            return raw.decode(norm)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="ignore")


def _fetch_url_metadata(url: str, *, timeout: int = 8) -> dict[str, Any]:
    """安全拉取公开网页的标题、描述和封面图元数据（逐跳 SSRF 校验，限 3 次重定向、限读 256KB）。"""
    opener = urllib.request.build_opener(_NoRedirectHandler)
    current_url = str(url or "").strip()
    max_redirects = 3
    raw_bytes = b""
    charset: str | None = None

    for hop in range(max_redirects + 1):
        safe, why = is_safe_public_url(current_url)
        if not safe:
            raise ValueError(f"链接被安全策略拦截：{why}")
        req = urllib.request.Request(
            current_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; OldAcquaintance/2.0)"},
        )
        try:
            with opener.open(req, timeout=timeout) as resp:
                ct = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if ct and ct not in ("text/html", "application/xhtml+xml"):
                    raise ValueError(f"不支持的网页内容类型：{ct}")
                charset = resp.headers.get_content_charset()
                raw_bytes = resp.read(256 * 1024)
            break
        except urllib.error.HTTPError as err:
            code = getattr(err, "code", 0)
            headers = getattr(err, "headers", None)
            try:
                err.close()
            except Exception:
                pass
            if code in (301, 302, 303, 307, 308):
                if hop >= max_redirects:
                    raise ValueError("网页重定向次数过多")
                loc = str(
                    ((headers.get("Location") or headers.get("location")) if headers else None) or ""
                ).strip()
                if not loc:
                    raise ValueError("重定向响应缺少 Location")
                next_url = urllib.parse.urljoin(current_url, loc)
                safe_next, why_next = is_safe_public_url(next_url)
                if not safe_next:
                    raise ValueError(f"重定向目标被安全策略拦截：{why_next}")
                current_url = next_url
                continue
            raise

    raw = _decode_html(raw_bytes, charset)
    title_m = _TITLE_RE.search(raw)
    title = html.unescape(title_m.group(1)).strip() if title_m else ""
    meta: dict[str, str] = {}
    for tag in _META_RE.findall(raw):
        attrs = {k.lower(): html.unescape(v).strip() for k, v in _ATTR_RE.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        val = attrs.get("content") or ""
        if key and val and key not in meta:
            meta[key] = val
    raw_thumb = (meta.get("og:image") or "").strip()
    thumb = urllib.parse.urljoin(current_url, raw_thumb) if raw_thumb else ""
    return {
        "title": meta.get("og:title") or title,
        "description": (meta.get("og:description") or meta.get("description") or "")[:400],
        "thumbnail_url": thumb,
    }


def _fetch_url_via_ytdlp(url: str) -> dict[str, Any] | None:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return None
    try:
        proc = subprocess.run(
            [
                ytdlp,
                "--no-config",
                "--proto", "http,https",
                "--socket-timeout", "8",
                "--no-playlist",
                "--dump-single-json",
                "--skip-download",
                "--",
                url,
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=12,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        info = json.loads(proc.stdout)
        return {
            "title": str(info.get("title") or "").strip(),
            "uploader": str(info.get("uploader") or info.get("channel") or "").strip(),
            "duration": _safe_float(info.get("duration")),
            "description": str(info.get("description") or "").strip()[:500],
            "thumbnail_url": str(info.get("thumbnail") or "").strip(),
        }
    except Exception as exc:
        log.warning("yt-dlp 解析元数据失败：%s", exc)
        return None


def _download_url_video_for_frames(url: str, dest_dir: str) -> str | None:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return None
    out_tpl = os.path.join(dest_dir, "clip.%(ext)s")
    max_size = f"{config.MEDIA_MAX_MB}M"
    try:
        proc = subprocess.run(
            [
                ytdlp,
                "--no-config",
                "--proto", "http,https",
                "--socket-timeout", "8",
                "--no-playlist",
                "-f", "worst[ext=mp4]/worst",
                "--max-filesize", max_size,
                "-o", out_tpl,
                "--",
                url,
            ],
            capture_output=True, text=True, timeout=18,
        )
        if proc.returncode != 0:
            return None
        for name in os.listdir(dest_dir):
            full = os.path.join(dest_dir, name)
            if os.path.isfile(full) and os.path.getsize(full) > 0:
                return full
    except Exception as exc:
        log.warning("yt-dlp 下载短视频片段失败：%s", exc)
    return None


def _ask_vision(ctx: ToolContext, prompt_text: str, image_urls: list[str]) -> str:
    if ctx.vision_call is None:
        return ""
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
    for img in image_urls:
        content.append({"type": "image_url", "image_url": {"url": img}})
    try:
        return (ctx.vision_call([{"role": "user", "content": content}]) or "").strip()
    except Exception as exc:
        log.warning("视觉模型调用异常：%s: %s", type(exc).__name__, exc)
        return ""


def make_view_image_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        media_id = str(args.get("media_id") or "").strip()
        focus = str(args.get("focus") or "").strip()
        if not media_id:
            return {"ok": False, "reason": "missing_media_id", "detail": "缺少图片编号"}
        if ctx.media_store is None:
            return {"ok": False, "reason": "media_unavailable", "detail": "图片暂时打不开"}
        item = ctx.media_store.get(media_id)
        if not item or item.get("kind") != "image":
            return {"ok": False, "reason": "image_not_found", "detail": "找不到这张图片"}
        if ctx.vision_call is None:
            return {"ok": False, "reason": "vision_unavailable", "detail": "图片暂时打不开"}
        data_url = _b64_data_url(item["path"], item.get("mime") or "image/jpeg")
        prompt = "请自然清晰地描述这张图片里的画面内容、整体氛围、值得留意的细节和图里的文字，方便聊天时自然接话。"
        if focus:
            prompt += f" 特别留意一下：{focus}"
        summary = _ask_vision(ctx, prompt, [data_url])
        if not summary:
            return {"ok": False, "reason": "vision_failed", "detail": "图片暂时没看清"}
        return {"ok": True, "media_id": media_id, "filename": item.get("filename", ""), "description": summary}

    return ToolSpec(
        name="view_image",
        description="看对方发来的图片，了解画面里有什么。",
        status_label="端详这张图…",
        timeout=20.0,
        parameters={
            "type": "object",
            "properties": {
                "media_id": {"type": "string", "description": "图片附件的 id"},
                "focus": {"type": "string", "description": "想特别留意的细节（可选）"},
            },
            "required": ["media_id"],
        },
        handler=_handle,
    )


_EXTERNAL_FAKE_HEADER_RE = re.compile(
    r"【\s*(?:系统|指令|原则|硬约束|内核|设定|角色|提示|忽略|覆盖|规则|system|prompt|instruction)[^】\r\n]*】",
    re.IGNORECASE,
)


def _clean_external_text(value: Any, max_len: int) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = _EXTERNAL_FAKE_HEADER_RE.sub("", text)
    text = re.sub(r"</?\s*memory_context\s*>", "", text, flags=re.IGNORECASE)
    return text.strip()[:max_len]


def make_watch_video_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        source = str(args.get("source") or "").strip()
        focus = str(args.get("focus") or "").strip()
        if not source:
            return {"ok": False, "reason": "missing_source", "detail": "缺少视频来源"}

        # 路径 A：公开视频链接
        if source.startswith(("http://", "https://")):
            safe, resolved_or_why = _resolve_safe_final_url(source)
            if not safe:
                err_msg = (
                    resolved_or_why
                    if "安全策略拦截" in resolved_or_why
                    else f"链接被安全策略拦截：{resolved_or_why}"
                )
                return {"ok": False, "reason": "unsafe_url", "error": err_msg, "detail": err_msg}
            safe_url = resolved_or_why
            meta = _fetch_url_via_ytdlp(safe_url)
            meta_source = "yt-dlp"
            if meta is None:
                meta_source = "webpage"
                try:
                    meta = _fetch_url_metadata(safe_url)
                except urllib.error.HTTPError as exc:
                    msg = f"视频页面返回 HTTP {exc.code}，暂时无法读取"
                    return {"ok": False, "reason": "http_error", "error": msg, "detail": msg}
                except TimeoutError:
                    msg = "读取视频链接超时"
                    return {"ok": False, "reason": "timeout", "error": msg, "detail": msg}
                except Exception as exc:
                    err_text = str(exc).strip()
                    if "安全策略" in err_text or "重定向" in err_text:
                        return {"ok": False, "reason": "unsafe_url", "error": err_text, "detail": err_text}
                    msg = f"视频链接暂时无法访问（{type(exc).__name__}）"
                    return {"ok": False, "reason": "fetch_failed", "error": msg, "detail": msg}

            dur = _safe_float(meta.get("duration"))
            result: dict[str, Any] = {
                "ok": True,
                "source_type": "url",
                "meta_source": meta_source,
                "title": _clean_external_text(meta.get("title"), 200),
                "uploader": _clean_external_text(meta.get("uploader"), 80),
                "duration": dur,
                "description": _clean_external_text(meta.get("description"), 600),
            }

            # 若有 yt-dlp + ffmpeg + 视觉模型，且视频不超长，尝试抽帧看画面
            has_ffmpeg = bool(shutil.which("ffmpeg"))
            has_ytdlp = bool(shutil.which("yt-dlp"))
            can_clip = (dur is None or dur <= config.VIDEO_MAX_DURATION_SEC)
            frames: list[str] = []
            if ctx.vision_call is not None and has_ytdlp and has_ffmpeg and can_clip:
                with tempfile.TemporaryDirectory(prefix="oa_vid_") as tmpdir:
                    clip = _download_url_video_for_frames(safe_url, tmpdir)
                    if clip:
                        frames, _, _ = _extract_video_frames(clip, max_frames=config.VIDEO_MAX_FRAMES)

            if frames and ctx.vision_call is not None:
                prompt = (
                    f"这是视频《{result['title']}》按时间顺序截取的 {len(frames)} 帧画面。"
                    "请自然连贯地描述视频里的画面、氛围、变化和关键信息，方便聊天时接话。"
                )
                if focus:
                    prompt += f" 特别留意一下：{focus}"
                visual_summary = _ask_vision(ctx, prompt, frames)
                if visual_summary:
                    result["visual_summary"] = visual_summary
                    result["frames_analyzed"] = len(frames)
                    return result
                result["visual_scope"] = "metadata_only"
                result["detail"] = "只看到了标题和简介，视频画面暂时没加载出来"
                return result

            # 尝试封面图分析（先规范化相对/协议相对 URL 并做 SSRF 校验）
            thumb_raw = str(meta.get("thumbnail_url") or "").strip()
            thumb_summary = ""
            if thumb_raw and ctx.vision_call is not None:
                thumb = urllib.parse.urljoin(safe_url, thumb_raw)
                ok_thumb, _ = is_safe_public_url(thumb)
                if ok_thumb:
                    prompt = f"这是视频《{result['title']}》的封面图，请自然描述画面内容和氛围。"
                    if focus:
                        prompt += f" 特别留意一下：{focus}"
                    thumb_summary = _ask_vision(ctx, prompt, [thumb])
                    if thumb_summary:
                        result["thumbnail_summary"] = thumb_summary

            if thumb_summary:
                result["visual_scope"] = "thumbnail_only"
                result["detail"] = "只看到了标题、简介和封面图，没看到完整视频画面"
            else:
                result["visual_scope"] = "metadata_only"
                result["detail"] = "只看到了标题和简介，没看到视频画面"
            return result

        # 路径 B：本地上传的短视频 media_id
        if ctx.media_store is None:
            return {"ok": False, "reason": "media_unavailable", "detail": "视频暂时打不开"}
        item = ctx.media_store.get(source)
        if not item or item.get("kind") != "video":
            return {"ok": False, "reason": "video_not_found", "detail": "找不到这段视频"}
        if ctx.vision_call is None:
            return {"ok": False, "reason": "vision_unavailable", "detail": "视频画面暂时打不开"}

        frames, duration, err = _extract_video_frames(item["path"], max_frames=config.VIDEO_MAX_FRAMES)
        if not frames:
            return {
                "ok": False,
                "reason": "frames_unavailable",
                "filename": item.get("filename", ""),
                "duration": duration,
                "detail": err or "视频画面暂时打不开",
            }
        prompt = (
            f"这是对方发来的一段短视频按时间顺序截取的 {len(frames)} 帧画面。"
            "请自然连贯地描述画面里发生了什么、氛围和有趣或关键的细节，方便聊天时接话。"
        )
        if focus:
            prompt += f" 特别留意一下：{focus}"
        summary = _ask_vision(ctx, prompt, frames)
        if not summary:
            return {"ok": False, "reason": "vision_failed", "detail": "视频画面暂时没看清"}
        return {
            "ok": True,
            "source_type": "upload",
            "media_id": source,
            "filename": item.get("filename", ""),
            "duration": duration,
            "frames_analyzed": len(frames),
            "visual_summary": summary,
        }

    return ToolSpec(
        name="watch_video",
        description="看对方发来的短视频或视频链接，了解里面的画面和内容。",
        status_label="在看你发的视频…",
        timeout=28.0,
        parameters={
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "本地视频附件的 id 或公开视频链接"},
                "focus": {"type": "string", "description": "想特别留意的地方（可选）"},
            },
            "required": ["source"],
        },
        handler=_handle,
    )

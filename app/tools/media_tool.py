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
        return [], None, "本机未安装 ffmpeg，暂时无法对视频抽帧"
    duration = _probe_video_duration(path)
    if duration is not None and duration > config.VIDEO_MAX_DURATION_SEC:
        return [], duration, f"视频时长 {duration:.0f}s 超过上限（{config.VIDEO_MAX_DURATION_SEC}s）"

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
            return [], duration, "视频抽帧超时"
        except Exception as exc:
            return [], duration, f"视频抽帧失败：{type(exc).__name__}"

        files = sorted(
            os.path.join(tmpdir, name)
            for name in os.listdir(tmpdir)
            if name.endswith(".jpg")
        )[:count]
        if not files:
            return [], duration, "未能从该视频中提取到有效画面帧"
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
            return {"ok": False, "error": "缺少图片 media_id"}
        if ctx.media_store is None:
            return {"ok": False, "error": "媒体存储未就绪"}
        item = ctx.media_store.get(media_id)
        if not item or item.get("kind") != "image":
            return {"ok": False, "error": f"找不到图片附件 {media_id}"}
        if ctx.vision_call is None:
            return {"ok": False, "error": "尚未配置独立视觉模型（WB_VISION_API_KEY / BASE_URL / MODEL），无法查看图片。"}
        data_url = _b64_data_url(item["path"], item.get("mime") or "image/jpeg")
        prompt = "请客观、简洁地描述这张图片里的主要内容、文字与细节。"
        if focus:
            prompt += f" 重点关注：{focus}"
        summary = _ask_vision(ctx, prompt, [data_url])
        if not summary:
            return {"ok": False, "error": "视觉模型未返回有效描述"}
        return {"ok": True, "media_id": media_id, "filename": item.get("filename", ""), "description": summary}

    return ToolSpec(
        name="view_image",
        description="按需查看用户上传的图片附件，返回客观画面内容描述。",
        status_label="看一下图片…",
        timeout=20.0,
        parameters={
            "type": "object",
            "properties": {
                "media_id": {"type": "string", "description": "用户消息附件里的图片 media_id"},
                "focus": {"type": "string", "description": "希望重点关注的细节（可选）"},
            },
            "required": ["media_id"],
        },
        handler=_handle,
    )


def make_watch_video_tool() -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        source = str(args.get("source") or "").strip()
        focus = str(args.get("focus") or "").strip()
        if not source:
            return {"ok": False, "error": "缺少视频 source（本地附件 media_id 或公开视频 URL）"}

        # 路径 A：公开视频链接
        if source.startswith(("http://", "https://")):
            safe, resolved_or_why = _resolve_safe_final_url(source)
            if not safe:
                err_msg = (
                    resolved_or_why
                    if "安全策略拦截" in resolved_or_why
                    else f"链接被安全策略拦截：{resolved_or_why}"
                )
                return {"ok": False, "error": err_msg}
            safe_url = resolved_or_why
            meta = _fetch_url_via_ytdlp(safe_url)
            meta_source = "yt-dlp"
            if meta is None:
                meta_source = "webpage"
                try:
                    meta = _fetch_url_metadata(safe_url)
                except Exception as exc:
                    return {"ok": False, "error": f"读取视频链接失败：{type(exc).__name__}"}

            dur = _safe_float(meta.get("duration"))
            result: dict[str, Any] = {
                "ok": True,
                "source_type": "url",
                "meta_source": meta_source,
                "title": meta.get("title") or "",
                "uploader": meta.get("uploader") or "",
                "duration": dur,
                "description": meta.get("description") or "",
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
                    f"以下是一段按时间顺序从视频《{result['title']}》中均匀抽取的 {len(frames)} 帧画面。"
                    "请客观总结视频的主要内容、画面变化和关键信息。"
                )
                if focus:
                    prompt += f" 重点关注：{focus}"
                visual_summary = _ask_vision(ctx, prompt, frames)
                if visual_summary:
                    result["visual_summary"] = visual_summary
                    result["frames_analyzed"] = len(frames)
                    return result
                result["note"] = "已抽取视频画面帧，但视觉模型调用失败或未返回有效描述；仅提供标题与简介元数据，回答时请如实说明不要脑补画面。"
                return result

            # 尝试封面图分析（先规范化相对/协议相对 URL 并做 SSRF 校验）
            thumb_raw = str(meta.get("thumbnail_url") or "").strip()
            thumb_summary = ""
            thumb_failed = False
            if thumb_raw and ctx.vision_call is not None:
                thumb = urllib.parse.urljoin(safe_url, thumb_raw)
                ok_thumb, _ = is_safe_public_url(thumb)
                if ok_thumb:
                    prompt = f"这是视频《{result['title']}》的封面图，请简要描述画面内容。"
                    if focus:
                        prompt += f" 重点关注：{focus}"
                    thumb_summary = _ask_vision(ctx, prompt, [thumb])
                    if thumb_summary:
                        result["thumbnail_summary"] = thumb_summary
                    else:
                        thumb_failed = True

            if ctx.vision_call is None:
                result["note"] = "尚未配置独立视觉模型（WB_VISION_*），仅获取到视频链接的标题与简介元数据，未观看画面，回答时请如实说明。"
            elif not has_ffmpeg:
                if thumb_summary:
                    result["note"] = "本机未安装 ffmpeg，无法逐帧观看；仅解析了视频标题/简介与封面图，回答时请如实边界，不要脑补未看到的片段。"
                elif thumb_failed:
                    result["note"] = "本机未安装 ffmpeg 且封面图视觉模型调用失败，仅获取到视频标题与简介元数据，回答时请如实说明。"
                else:
                    result["note"] = "本机未安装 ffmpeg，无法对视频抽帧，仅获取到视频标题与简介元数据，回答时请如实说明。"
            elif thumb_summary:
                result["note"] = "仅解析了视频标题/简介与封面（未逐帧观看），回答时请如实边界，不要脑补未看到的片段。"
            elif thumb_failed:
                result["note"] = "视觉模型调用失败，未能分析视频画面或封面，仅获取到视频标题与简介元数据，回答时请如实说明。"
            else:
                result["note"] = "仅获取到视频链接的标题与简介元数据，未逐帧观看画面，回答时请如实说明。"
            return result

        # 路径 B：本地上传的短视频 media_id
        if ctx.media_store is None:
            return {"ok": False, "error": "媒体存储未就绪"}
        item = ctx.media_store.get(source)
        if not item or item.get("kind") != "video":
            return {"ok": False, "error": f"找不到视频附件 {source}"}
        if ctx.vision_call is None:
            return {
                "ok": False,
                "error": "尚未配置独立视觉模型（WB_VISION_API_KEY / BASE_URL / MODEL），暂时无法观看视频画面。",
            }

        frames, duration, err = _extract_video_frames(item["path"], max_frames=config.VIDEO_MAX_FRAMES)
        if not frames:
            return {
                "ok": False,
                "filename": item.get("filename", ""),
                "duration": duration,
                "error": err or "无法从视频中抽取画面帧",
            }
        prompt = (
            f"以下是一段用户上传的短视频（文件名 {item.get('filename', '')}）按时间顺序均匀抽取的 "
            f"{len(frames)} 帧画面。请客观、连贯地概括画面里发生了什么、人物/物体和关键细节。"
        )
        if focus:
            prompt += f" 重点关注：{focus}"
        summary = _ask_vision(ctx, prompt, frames)
        if not summary:
            return {"ok": False, "error": "视觉模型未返回有效描述"}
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
        description="按需观看用户上传的短视频附件（传入 media_id）或公开视频链接（传入 http/https URL），返回客观画面与内容摘要。",
        status_label="看一下视频…",
        timeout=28.0,
        parameters={
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "本地视频附件的 media_id 或公开视频 URL"},
                "focus": {"type": "string", "description": "希望重点关注的问题或细节（可选）"},
            },
            "required": ["source"],
        },
        handler=_handle,
    )

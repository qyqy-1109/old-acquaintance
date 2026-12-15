"""前端构建守卫（V2 React + Vite + Tailwind v4）：
校验 `app/views/` 编译产物完整、零外部 CDN 资源、零旧演人入口残留。

改动 `frontend/` 源码后请先执行 `npm run build:frontend`，再运行本测试。
"""
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
VIEWS = ROOT / "app" / "views"
HTML = VIEWS / "index.html"
ASSETS = VIEWS / "assets"
FRONTEND_SRC = ROOT / "frontend" / "src"


def _built_asset_paths() -> list[Path]:
    assert HTML.exists(), "app/views/index.html missing — run `npm run build:frontend`"
    html = HTML.read_text(encoding="utf-8")
    refs = re.findall(r'(?:src|href)="/static/([^"]+)"', html)
    assert refs, "index.html must reference built /static/assets/* files"
    paths = []
    for rel in refs:
        p = VIEWS / rel
        assert p.exists(), f"referenced asset missing: {rel}"
        assert p.stat().st_size > 0, f"referenced asset is empty: {rel}"
        paths.append(p)
    return paths


def test_vite_bundle_is_present_and_complete():
    paths = _built_asset_paths()
    css_files = [p for p in paths if p.suffix == ".css"]
    js_files = [p for p in paths if p.suffix == ".js"]
    assert css_files, "compiled CSS bundle missing from index.html"
    assert js_files, "compiled JS bundle missing from index.html"
    css = css_files[0].read_text(encoding="utf-8")
    assert len(css) > 10000, f"compiled CSS is suspiciously small ({len(css)} bytes)"
    assert ".sunlit-canvas" in css, "Plan E canvas styling missing from compiled CSS"
    assert ".dynamic-island" in css, "Dynamic Island styling missing from compiled CSS"
    assert ".window-shutter-left" in css, "Two-stage splash shutter styling missing from compiled CSS"
    assert "prefers-reduced-motion" in css, "reduced-motion accessibility guard missing from compiled CSS"


def test_no_external_cdn_resources():
    """离线/内网部署硬约束：HTML 与编译 CSS 中不得引入外部 http(s) 字体/脚本/样式 CDN。"""
    external: list[str] = []
    html = HTML.read_text(encoding="utf-8")
    for match in re.finditer(r'(?:src|href)\s*=\s*"(?:https?:)?//[^"]+"', html):
        external.append(f"index.html: {match.group(0)}")
    for css_file in ASSETS.glob("*.css"):
        text = css_file.read_text(encoding="utf-8")
        for match in re.finditer(r'url\(\s*["\']?(?:https?:)?//[^)"\']+', text):
            external.append(f"{css_file.name}: {match.group(0)}")
    assert not external, "外部资源会让离线/内网部署白屏（本仓要求零 CDN）: " + "; ".join(external)


def test_no_legacy_scripted_markers_in_frontend_source():
    """减法硬验收：新前端源码中不得残留旧演人视图或角色卡接口调用。"""
    forbidden = (
        "/api/life",
        "/api/relationship",
        "/api/pending",
        "/api/greeting",
        "/api/persona",
        "WB_EMOTION_API_KEY",
    )
    hits: list[str] = []
    for path in FRONTEND_SRC.rglob("*.ts*"):
        text = path.read_text(encoding="utf-8")
        for marker in forbidden:
            if marker in text:
                hits.append(f"{path.relative_to(ROOT)}: {marker}")
    assert not hits, "发现旧演人接口残留: " + ", ".join(hits)


if __name__ == "__main__":
    test_vite_bundle_is_present_and_complete()
    test_no_external_cdn_resources()
    test_no_legacy_scripted_markers_in_frontend_source()
    print("frontend build (Vite + React + Plan E): all checks passed")

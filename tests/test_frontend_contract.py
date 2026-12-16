"""Check that the backend serves all Vite page resources and V2 minimal UI contracts hold."""
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient
from app.main import app


class PageResources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.resources: set[str] = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "img") and attrs.get("src"):
            self.resources.add(attrs["src"])
        if tag == "link" and attrs.get("href"):
            self.resources.add(attrs["href"])


def test_frontend_resources_are_served():
    client = TestClient(app)
    try:
        page = client.get("/")
        assert page.status_code == 200
        assert "no-store" in page.headers["cache-control"]
        assert '<div id="root"></div>' in page.text
        parsed = PageResources()
        parsed.feed(page.text)
        assert parsed.resources, "the page must load its scripts, styles and icon"
        for url in parsed.resources:
            if url.startswith(("/favicon.ico", "/manifest.webmanifest", "/apple-touch-icon.png")):
                response = client.get(url)
                assert response.status_code == 200, f"{url}: {response.status_code}"
                assert response.content, f"empty resource: {url}"
                continue
            assert url.startswith("/static/"), f"unexpected external resource: {url}"
            response = client.get(url)
            assert response.status_code == 200, f"{url}: {response.status_code}"
            assert response.content, f"empty resource: {url}"
    finally:
        client.close()


def test_legacy_scripted_endpoints_remain_removed():
    """减法硬验收：关系看板、生活线、角色卡与主动问候路由必须保持 404。"""
    client = TestClient(app)
    try:
        for path in ("/api/life", "/api/relationship", "/api/pending", "/api/greeting", "/api/persona"):
            res = client.get(path)
            assert res.status_code == 404, f"旧路由未撤干净：{path} -> {res.status_code}"
    finally:
        client.close()


def test_v2_plan_e_bundle_contains_core_contracts():
    """校验编译后的前端包包含 V2 四视图、独立视觉配置、按需定位与两段式推窗开屏。"""
    client = TestClient(app)
    try:
        page = client.get("/")
        parsed = PageResources()
        parsed.feed(page.text)
        js_urls = [u for u in parsed.resources if u.endswith(".js")]
        assert js_urls, "no JS bundle referenced by index.html"
        bundle = "\n".join(client.get(u).text for u in js_urls)
        for marker in (
            "/api/chat/stream",
            "/api/media/upload",
            "/api/export",
            "/api/kernel",
            "/api/world",
            "/api/loops",
            "WB_VISION_API_KEY",
            "WB_VISION_MODEL",
            "WB_AMAP_KEY",
            "window-shutter-left",
            "dynamic-island",
        ):
            assert marker in bundle, f"V2 前端产物缺少关键契约：{marker}"
    finally:
        client.close()


if __name__ == "__main__":
    test_frontend_resources_are_served()
    test_legacy_scripted_endpoints_remain_removed()
    test_v2_plan_e_bundle_contains_core_contracts()
    print("frontend contract: all checks passed")

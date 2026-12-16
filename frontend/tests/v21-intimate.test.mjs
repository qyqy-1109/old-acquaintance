import assert from "node:assert/strict";
import test from "node:test";
import { ApiClient } from "../src/lib/api.ts";
import { computeKeyboardState } from "../src/lib/useMobileKeyboard.ts";
import { readEvents } from "../src/lib/sse.ts";
import {
  KERNEL_PRESETS,
  LIMITS,
  TOOL_COPY,
  formatChatTimestamp,
  inferToolFromLabel,
  shouldShowTimeDivider,
  toolDoneLabel,
  toolRunningLabel,
} from "../src/lib/labels.ts";

function memoryStorage(values = {}) {
  const items = new Map(Object.entries(values));
  return {
    getItem: key => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: key => items.delete(key),
  };
}

test("ApiClient.updateKernel and parseKernelCard match V2.1 contract", async () => {
  const requests = [];
  const client = new ApiClient({
    storage: memoryStorage(),
    fetchImpl: async (path, options) => {
      requests.push({
        path,
        method: options.method,
        body: options.body ? JSON.parse(options.body) : undefined,
        headers: new Headers(options.headers),
      });
      if (path === "/api/kernel/parse") {
        return Response.json({
          draft: { name: "周念", call_user: "笨蛋", user_call_me: "念念" },
          source: "json",
        });
      }
      return Response.json({ ok: true });
    },
  });
  client.setIdentity("token", "tok-v21");

  await client.updateKernel({
    name: "周念",
    call_user: "笨蛋",
    user_call_me: "念念",
    core: "嘴硬心软",
    relationship: "青梅恋人",
    principles: ["像发微信一样用短句"],
    voice_samples: [{ user: "好累", assistant: "快歇会儿" }],
    greeting: "回来了？",
  });
  const parsed = await client.parseKernelCard('{"name":"周念"}');
  await client.clearChat();

  assert.equal(requests[0].path, "/api/kernel");
  assert.equal(requests[0].method, "PUT");
  assert.equal(requests[0].body.call_user, "笨蛋");
  assert.equal(requests[0].body.user_call_me, "念念");
  assert.equal(requests[0].body.relationship, "青梅恋人");
  assert.equal(requests[0].body.greeting, "回来了？");
  assert.deepEqual(requests[0].body.voice_samples, [{ user: "好累", assistant: "快歇会儿" }]);

  assert.equal(requests[1].path, "/api/kernel/parse");
  assert.equal(requests[1].method, "POST");
  assert.deepEqual(requests[1].body, { raw_text: '{"name":"周念"}' });
  assert.equal(parsed.source, "json");
  assert.equal(parsed.draft.name, "周念");

  assert.equal(requests[2].path, "/api/clear");
  assert.equal(requests[2].method, "POST");
});

test("KERNEL_PRESETS provides 4 complete AI girlfriend presets", () => {
  assert.equal(KERNEL_PRESETS.length, 4);
  assert.deepEqual(
    KERNEL_PRESETS.map(p => p.name),
    ["周念", "沈知微", "夏柠", "顾清晏"],
  );
  assert.equal(LIMITS.kernelCore, 1000);
  for (const preset of KERNEL_PRESETS) {
    assert.ok(preset.call_user.length > 0);
    assert.ok(preset.user_call_me.length > 0);
    assert.ok(preset.core.length > 20);
    assert.ok(preset.core.includes("成年"));
    assert.ok(preset.relationship.length > 10);
    assert.ok(preset.greeting.length > 5);
    assert.ok(preset.principles.length >= 3);
    assert.ok(!preset.principles.some(p => p.includes("平等的成年人")));
    assert.ok(preset.voice_samples.length >= 2);
  }
});

test("Tool status and footnote copy use natural human phrasing", () => {
  assert.equal(TOOL_COPY.get_weather.running, "看了眼天气…");
  assert.equal(toolRunningLabel("get_weather"), "看了眼天气…");
  assert.equal(toolDoneLabel("get_weather"), "顺手看了眼天气");
  assert.equal(toolRunningLabel("recall_memory"), "想起一件事…");
  assert.equal(toolDoneLabel("recall_memory"), "想起以前聊过的一件事");
  assert.equal(toolDoneLabel("recall_memory", undefined, "没翻到相关旧事"), "试着回忆了一下");
  assert.equal(toolDoneLabel("recall_memory", undefined, "翻到 回忆 2 条"), "想起以前聊过的一件事");
  assert.equal(toolDoneLabel("world", "年糕"), "想起关于「年糕」的事");
  assert.equal(toolRunningLabel("view_image"), "端详这张图…");
  assert.equal(toolDoneLabel("view_image"), "看了看你发的图");
  assert.equal(toolRunningLabel("watch_video"), "在看你发的视频…");
  assert.equal(toolDoneLabel("watch_video"), "看完了这段视频");
  assert.equal(inferToolFromLabel("看看天气…"), "get_weather");
  assert.equal(inferToolFromLabel("搜索附近地点"), "search_places");
});

test("WeChat-style timestamp divider and formatting rules", () => {
  const now = new Date(2026, 11, 15, 16, 0, 0); // 2026-12-15 16:00
  const today1520 = Math.floor(new Date(2026, 11, 15, 15, 20, 0).getTime() / 1000);
  const today1530 = Math.floor(new Date(2026, 11, 15, 15, 30, 0).getTime() / 1000);
  const today1550 = Math.floor(new Date(2026, 11, 15, 15, 50, 0).getTime() / 1000);
  const yesterday2240 = Math.floor(new Date(2026, 11, 14, 22, 40, 0).getTime() / 1000);
  const dec12 = Math.floor(new Date(2026, 11, 12, 19, 5, 0).getTime() / 1000);

  assert.equal(shouldShowTimeDivider(undefined, today1520), true);
  assert.equal(shouldShowTimeDivider(today1520, today1530), false); // 10 min <= 15 min
  assert.equal(shouldShowTimeDivider(today1530, today1550), true); // 20 min > 15 min
  assert.equal(shouldShowTimeDivider(yesterday2240, today1520), true); // cross day

  assert.equal(formatChatTimestamp(today1520, now), "今天 15:20");
  assert.equal(formatChatTimestamp(yesterday2240, now), "昨天 22:40");
  assert.equal(formatChatTimestamp(dec12, now), "12月12日 19:05");
});

test("computeKeyboardState distinguishes soft keyboard from browser address bar", () => {
  // 无遮挡：普通视口
  assert.deepEqual(computeKeyboardState(844, 844, 0), {
    keyboardOpen: false,
    keyboardInset: 0,
  });

  // 地址栏收起/展开（~60px）及临界值 110px 不应误判为软键盘
  assert.deepEqual(computeKeyboardState(844, 784, 0), {
    keyboardOpen: false,
    keyboardInset: 60,
  });
  assert.deepEqual(computeKeyboardState(844, 734, 0), {
    keyboardOpen: false,
    keyboardInset: 110,
  });

  // 软键盘弹出（> 110px）准确识别
  assert.deepEqual(computeKeyboardState(844, 520, 0), {
    keyboardOpen: true,
    keyboardInset: 324,
  });

  // 考虑 iOS visualViewport.offsetTop 偏移
  assert.deepEqual(computeKeyboardState(844, 500, 24), {
    keyboardOpen: true,
    keyboardInset: 320,
  });

  // Android resizes-content：innerHeight 与 visualHeight 同步缩小，靠 baselineHeight 识别软键盘
  assert.deepEqual(computeKeyboardState(520, 520, 0, 844), {
    keyboardOpen: true,
    keyboardInset: 324,
  });

  // 负差值兜底归零
  assert.deepEqual(computeKeyboardState(800, 820, 0), {
    keyboardOpen: false,
    keyboardInset: 0,
  });
});

test("readEvents falls back to response.text() when ReadableStream getReader is unavailable", async () => {
  const received = [];
  const fakeResponse = {
    body: null,
    async text() {
      return (
        'data: {"type":"delta","text":"在呢"}\n\n' +
        'data: {"type":"done","memory_note":"ok"}\n\n'
      );
    },
  };
  await readEvents(fakeResponse, ev => received.push(ev));
  assert.equal(received.length, 2);
  assert.equal(received[0].text, "在呢");
  assert.equal(received[1].type, "done");
});

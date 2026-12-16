import assert from "node:assert/strict";
import test from "node:test";
import { ApiClient } from "../src/lib/api.ts";
import { computeKeyboardState } from "../src/lib/useMobileKeyboard.ts";
import { readEvents } from "../src/lib/sse.ts";
import * as labels from "../src/lib/labels.ts";
import {
  KERNEL_EXPAND_HINTS,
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

test("ApiClient.updateKernel, parseKernelCard and seedWorld match single-protagonist contract", async () => {
  const requests = [];
  const client = new ApiClient({
    storage: memoryStorage(),
    fetchImpl: async (path, options) => {
      const parsedBody = options.body ? JSON.parse(options.body) : undefined;
      requests.push({
        path,
        method: options.method,
        body: parsedBody,
        headers: new Headers(options.headers),
      });
      if (path === "/api/kernel/parse") {
        return Response.json({
          draft: {
            name: "沈知微",
            call_user: "",
            user_call_me: "知微",
            life_notes: "数位板边常放半杯晾凉的乌龙茶",
            speech_style: "轻缓克制，留白停顿",
            emotional_pattern: "讨厌被敷衍催着交差",
          },
          source: parsedBody?.mode === "expand" ? "llm" : "json",
        });
      }
      if (path === "/api/world/seed") {
        return Response.json({
          added: 12,
          skipped: 0,
          total: 12,
          entries: [{ id: 1, subject: "北向画室", aliases: ["画室"], content: "光线很稳", updated_at: 1 }],
        });
      }
      return Response.json({ ok: true });
    },
  });
  client.setIdentity("token", "tok-v21");

  await client.updateKernel({
    name: "沈知微",
    call_user: "",
    user_call_me: "知微",
    core: "25岁自由绘本插画师，慢热细腻",
    relationship: "细水长流的同频旧识",
    life_notes: "夜猫子作息，画稿时桌上总放半杯晾凉的凤凰单丛",
    speech_style: "轻缓短句，口癖「嗯/有点/算了」，禁用「加油鸭/亲爱的」",
    emotional_pattern: "雷点是敷衍回「嗯嗯好的」，低落时只想安静待一会儿",
    principles: ["语气平缓有分寸，不用模板化安慰"],
    voice_samples: [{ user: "刚下班好累", assistant: "嗯，到家先别看手机了，洗把冷水脸歇歇。" }],
    greeting: "刚把晾凉的乌龙倒了重泡。你今天忙完了吗？",
  });
  const parsedDefault = await client.parseKernelCard('{"name":"沈知微"}');
  const parsedExpand = await client.parseKernelCard("让沈知微多一点毒舌吐槽，少一点慢热", "expand");
  const seeded = await client.seedWorld();
  await client.clearChat();

  assert.equal(requests[0].path, "/api/kernel");
  assert.equal(requests[0].method, "PUT");
  assert.equal(requests[0].body.name, "沈知微");
  assert.equal(requests[0].body.call_user, "");
  assert.equal(requests[0].body.user_call_me, "知微");
  assert.equal(requests[0].body.relationship, "细水长流的同频旧识");
  assert.equal(requests[0].body.life_notes, "夜猫子作息，画稿时桌上总放半杯晾凉的凤凰单丛");
  assert.equal(requests[0].body.speech_style, "轻缓短句，口癖「嗯/有点/算了」，禁用「加油鸭/亲爱的」");
  assert.equal(requests[0].body.emotional_pattern, "雷点是敷衍回「嗯嗯好的」，低落时只想安静待一会儿");
  assert.equal(requests[0].body.greeting, "刚把晾凉的乌龙倒了重泡。你今天忙完了吗？");
  assert.deepEqual(requests[0].body.voice_samples, [
    { user: "刚下班好累", assistant: "嗯，到家先别看手机了，洗把冷水脸歇歇。" },
  ]);

  assert.equal(requests[1].path, "/api/kernel/parse");
  assert.equal(requests[1].method, "POST");
  assert.deepEqual(requests[1].body, { raw_text: '{"name":"沈知微"}', mode: "parse" });
  assert.equal(parsedDefault.source, "json");
  assert.equal(parsedDefault.draft.name, "沈知微");
  assert.equal(parsedDefault.draft.life_notes, "数位板边常放半杯晾凉的乌龙茶");

  assert.equal(requests[2].path, "/api/kernel/parse");
  assert.equal(requests[2].method, "POST");
  assert.deepEqual(requests[2].body, {
    raw_text: "让沈知微多一点毒舌吐槽，少一点慢热",
    mode: "expand",
  });
  assert.equal(parsedExpand.source, "llm");
  assert.equal(parsedExpand.draft.speech_style, "轻缓克制，留白停顿");

  assert.equal(requests[3].path, "/api/world/seed");
  assert.equal(requests[3].method, "POST");
  assert.equal(requests[3].body, undefined);
  assert.equal(seeded.added, 12);
  assert.equal(seeded.skipped, 0);
  assert.equal(seeded.total, 12);
  assert.equal(seeded.entries[0].subject, "北向画室");

  assert.equal(requests[4].path, "/api/clear");
  assert.equal(requests[4].method, "POST");
});

test("labels removes KERNEL_PRESETS while keeping LIMITS and KERNEL_EXPAND_HINTS intact", () => {
  assert.equal("KERNEL_PRESETS" in labels, false);
  assert.equal(LIMITS.kernelCore, 1000);
  assert.equal(LIMITS.kernelRelationship, 400);
  assert.equal(LIMITS.kernelLifeNotes, 400);
  assert.equal(LIMITS.kernelSpeechStyle, 300);
  assert.equal(LIMITS.kernelEmotionalPattern, 300);
  assert.equal(LIMITS.kernelGreeting, 200);
  assert.equal(LIMITS.kernelPrinciples, 5);
  assert.equal(LIMITS.voiceSamplesMax, 4);
  assert.ok(KERNEL_EXPAND_HINTS.length >= 3 && KERNEL_EXPAND_HINTS.length <= 4);
  for (const hint of KERNEL_EXPAND_HINTS) {
    assert.ok(typeof hint === "string" && hint.trim().length > 8);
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

import assert from "node:assert/strict";
import test from "node:test";
import { ApiClient, ApiError } from "../frontend/src/lib/api.ts";
import { readEvents } from "../frontend/src/lib/sse.ts";
import { AudioPlayer } from "../frontend/src/lib/audio.ts";

function storage(values = {}) {
  const items = new Map(Object.entries(values));
  return {
    getItem: key => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, value),
    removeItem: key => items.delete(key),
  };
}

test("password login receives a token and never persists the password", async () => {
  const saved = storage();
  const requests = [];
  const client = new ApiClient({ storage: saved, fetchImpl: async (path, options) => {
    requests.push({ path, ...options, headers: new Headers(options.headers) });
    return Response.json(path === "/api/auth/login" ? { access_token: "session-token", username: "小林" } : { ok: true });
  } });
  await client.login("小林", "a-good-password");
  await client.json("/api/state");
  assert.deepEqual(JSON.parse(requests[0].body), { username: "小林", password: "a-good-password" });
  assert.equal(requests[0].headers.has("Authorization"), false);
  assert.equal(requests[1].headers.get("Authorization"), "Bearer session-token");
  assert.equal(saved.getItem("auth_token"), "session-token");
  assert.equal(saved.getItem("auth_username"), "小林");
  assert.equal(saved.getItem("password"), null);
  assert.equal(saved.getItem("user_id"), null);
});

test("legacy claim sends the authenticated request and returns the server decision", async () => {
  const requests = [];
  const client = new ApiClient({ storage: storage(), fetchImpl: async (path, options) => {
    requests.push({ path, method: options.method, headers: new Headers(options.headers), body: options.body });
    return Response.json({ claimed: true, storage_uid: "" });
  } });
  client.setIdentity("token", "session-token");

  const result = await client.claimLegacy();

  assert.deepEqual(result, { claimed: true, storage_uid: "" });
  assert.equal(requests.length, 1);
  assert.equal(requests[0].path, "/api/auth/legacy");
  assert.equal(requests[0].method, "POST");
  assert.equal(requests[0].headers.get("Authorization"), "Bearer session-token");
  assert.equal(requests[0].body, undefined);
});

test("anonymous login failure preserves the server credential error", async () => {
  const client = new ApiClient({ storage: storage(), fetchImpl: async () =>
    Response.json({ detail: "账号或密码不正确。" }, { status: 401 }) });
  await assert.rejects(client.login("小林", "wrong"), error => error.status === 401 && error.message === "账号或密码不正确。");
});

test("logout calls the server with its token and clears saved identity", async () => {
  const saved = storage({ auth_token: "session-token", auth_username: "小林" });
  let request;
  const client = new ApiClient({ storage: saved, fetchImpl: async (path, options) => {
    request = { path, ...options, headers: new Headers(options.headers) };
    return Response.json({ ok: true });
  } });
  client.restoreIdentity();
  await client.logout();
  assert.equal(request.path, "/api/auth/logout");
  assert.equal(request.headers.get("Authorization"), "Bearer session-token");
  assert.equal(saved.getItem("auth_token"), null);
  assert.equal(saved.getItem("auth_username"), null);
});

test("Chinese and literal percent nicknames remain valid HTTP identities", async () => {
  const saved = storage();
  let headers;
  const client = new ApiClient({ storage: saved, fetchImpl: async (_path, options) => {
    headers = new Headers(options.headers);
    return Response.json({ ok: true });
  } });
  for (const name of ["\u5976\u9f99", "A+B 100%", "%E5%A5%B6", "M\u00e9lanie"]) {
    client.setIdentity("nickname", name);
    await client.json("/api/state");
    assert.equal(decodeURIComponent(headers.get("X-User-Id")), name);
    assert.equal(headers.get("X-User-Id-Encoding"), "percent-encoded");
    client.persistIdentity();
    assert.equal(saved.getItem("user_id"), name);
  }
});

test("saved tokens take precedence and anonymous health requests have no identity", async () => {
  const saved = storage({ auth_token: "issued-token", user_id: "old-name" });
  let headers;
  const client = new ApiClient({ storage: saved, fetchImpl: async (_path, options) => {
    headers = new Headers(options.headers);
    return Response.json({ ok: true });
  } });
  assert.equal(client.restoreIdentity(), true);
  await client.json("/api/state");
  assert.equal(headers.get("Authorization"), "Bearer issued-token");
  assert.equal(headers.has("X-User-Id"), false);
  await client.json("/api/healthz", { anonymous: true });
  assert.equal(headers.has("Authorization"), false);
});

test("401 clears both credentials and invokes recovery once", async () => {
  const saved = storage({ auth_token: "expired", user_id: "old-name" });
  let recovered = 0;
  const client = new ApiClient({ storage: saved, onUnauthorized: () => recovered++,
    fetchImpl: async () => Response.json({ detail: "expired" }, { status: 401 }) });
  client.restoreIdentity();
  await assert.rejects(client.json("/api/state"), error => error instanceof ApiError && error.status === 401);
  assert.equal(saved.getItem("auth_token"), null);
  assert.equal(saved.getItem("user_id"), null);
  assert.equal(client.identity.value, "");
  assert.equal(recovered, 1);
});

test("POST JSON and SSE requests use the same encoded identity", async () => {
  const requests = [];
  const client = new ApiClient({ storage: storage(), fetchImpl: async (path, options) => {
    requests.push({ path, ...options, headers: new Headers(options.headers) });
    return Response.json({ ok: true });
  } });
  client.setIdentity("nickname", "\u5976\u9f99");
  await client.json("/api/command", { method: "POST", body: { command: "/loops" } });
  await client.request("/api/chat/stream", { method: "POST", body: JSON.stringify({ message: "hello" }) });
  assert.equal(requests[0].body, '{"command":"/loops"}');
  assert.equal(requests[0].headers.get("Content-Type"), "application/json");
  assert.equal(requests[0].headers.get("X-User-Id"), requests[1].headers.get("X-User-Id"));
});

test("SSE preserves UTF-8 split packets, CRLF and all five event types", async () => {
  const events = [
    { type: "meta", recalled: [{ text: "memory" }] },
    { type: "delta", text: "\u4f60\u597d" },
    { type: "done", memory_note: "saved" },
    { type: "audio", wav_b64: "YXVkaW8=" },
    { type: "audio_end" },
  ];
  const bytes = new TextEncoder().encode(events.map(value => `data: ${JSON.stringify(value)}\r\n\r\n`).join(""));
  const body = new ReadableStream({ start(controller) {
    for (let i = 0; i < bytes.length; i += 2) controller.enqueue(bytes.slice(i, i + 2));
    controller.close();
  } });
  const received = [];
  await readEvents(new Response(body), value => received.push(value));
  assert.deepEqual(received, events);
});

test("SSE rejects incomplete responses rather than claiming success", async () => {
  const body = new ReadableStream({ start(controller) {
    controller.enqueue(new TextEncoder().encode('data: {"type":"delta","text":"partial"}\n\n'));
    controller.close();
  } });
  await assert.rejects(readEvents(new Response(body), () => {}), /中断/);
});

test("SSE shows a model connection error after preserving partial text", async () => {
  const events = [];
  const body = new ReadableStream({ start(controller) {
    controller.enqueue(new TextEncoder().encode(
      'data: {"type":"delta","text":"部分回答"}\n\n' +
      'data: {"type":"error","message":"模型连接失败，请稍后重试。"}\n\n'));
    controller.close();
  } });
  await assert.rejects(readEvents(new Response(body), value => events.push(value)),
    /模型连接失败/);
  assert.equal(events[0].text, "部分回答");
});

test("cancelling after response headers still aborts the streaming body", async () => {
  let transportSignal;
  const client = new ApiClient({ storage: storage(), fetchImpl: async (_path, options) => {
    transportSignal = options.signal;
    return new Response("data: streaming");
  } });
  const controller = new AbortController();
  await client.request("/api/chat/stream", { signal: controller.signal });
  controller.abort();
  assert.equal(transportSignal.aborted, true);
});

test("a late 401 from the previous identity cannot sign out the new identity", async () => {
  let resolve;
  let recovered = 0;
  const client = new ApiClient({ storage: storage(), onUnauthorized: () => recovered++,
    fetchImpl: () => new Promise(done => { resolve = done; }) });
  client.setIdentity("token", "old-token");
  const old = client.json("/api/state");
  client.setIdentity("token", "new-token");
  resolve(Response.json({ detail: "expired" }, { status: 401 }));
  await assert.rejects(old, error => error.status === 401);
  assert.equal(client.identity.value, "new-token");
  assert.equal(recovered, 0);
});

test("an MSE failure retains every audio chunk for the Blob fallback", async () => {
  const saved = { Audio: globalThis.Audio, MediaSource: globalThis.MediaSource,
    create: URL.createObjectURL, revoke: URL.revokeObjectURL };
  const blobs = [];
  let source;
  class BrokenSource extends EventTarget {
    static isTypeSupported() { return true; }
    constructor() { super(); source = this; }
    addSourceBuffer() { throw new Error("MSE unavailable"); }
  }
  try {
    globalThis.MediaSource = BrokenSource;
    globalThis.Audio = class { pause() {} play() { return Promise.resolve(); } };
    URL.createObjectURL = value => { if (value instanceof Blob) blobs.push(value); return "blob:test"; };
    URL.revokeObjectURL = () => {};
    const player = new AudioPlayer();
    player.reset();
    player.pushBase64("YWJj");
    source.dispatchEvent(new Event("sourceopen"));
    player.pushBase64("ZGVm");
    player.end();
    assert.equal(blobs.length, 1);
    assert.equal(await blobs[0].text(), "abcdef");
    player.stop();
  } finally {
    globalThis.Audio = saved.Audio;
    globalThis.MediaSource = saved.MediaSource;
    URL.createObjectURL = saved.create;
    URL.revokeObjectURL = saved.revoke;
  }
});

test("SSE parses full V2 stream sequence with tool status, trace, bubble_break, and done timing", async () => {
  const events = [
    { type: "meta", recalled: [{ kind: "world", subject: "年糕", text: "橘猫" }] },
    { type: "delta", text: "我先帮你查一下" },
    { type: "status", label: "看看天气…" },
    { type: "tool_trace", items: [{ name: "get_weather", ok: true, elapsed_ms: 42, summary: "晴 24℃" }] },
    { type: "bubble_break" },
    { type: "delta", text: "杭州今天晴，24度。" },
    {
      type: "done",
      tools: [{ name: "get_weather", ok: true, elapsed_ms: 42, summary: "晴 24℃" }],
      timing: { prepare_ms: 15, first_token_ms: 88, stream_ms: 210 },
    },
    { type: "audio", wav_b64: "YXVkaW8=" },
    { type: "audio_end" },
  ];
  const bytes = new TextEncoder().encode(events.map(value => `data: ${JSON.stringify(value)}\n\n`).join(""));
  const body = new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += 7) controller.enqueue(bytes.slice(i, i + 7));
      controller.close();
    },
  });
  const received = [];
  await readEvents(new Response(body), value => received.push(value));
  assert.deepEqual(received, events);
});

test("ApiClient.uploadMedia sends FormData without forcing JSON Content-Type", async () => {
  const requests = [];
  const client = new ApiClient({
    storage: storage(),
    fetchImpl: async (path, options) => {
      requests.push({ path, method: options.method, body: options.body, headers: new Headers(options.headers) });
      return Response.json({
        item: { id: "img_123", kind: "image", mime: "image/png", filename: "cat.png", size: 12 },
      });
    },
  });
  client.setIdentity("token", "tok-upload");
  const file = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], "cat.png", { type: "image/png" });
  const res = await client.uploadMedia(file);

  assert.equal(res.item.id, "img_123");
  assert.equal(requests.length, 1);
  assert.equal(requests[0].path, "/api/media/upload");
  assert.equal(requests[0].method, "POST");
  assert.ok(requests[0].body instanceof FormData);
  assert.equal(requests[0].headers.has("Content-Type"), false);
  assert.equal(requests[0].headers.get("Authorization"), "Bearer tok-upload");
});

test("ApiClient V2 resource helpers send expected paths, methods, and payloads", async () => {
  const requests = [];
  const client = new ApiClient({
    storage: storage(),
    fetchImpl: async (path, options) => {
      requests.push({ path, method: options.method, body: options.body, headers: new Headers(options.headers) });
      return Response.json({ ok: true });
    },
  });
  client.setIdentity("token", "tok-v2");

  await client.updateKernel({ name: "小满", core: "自然克制", principles: ["不编造"] });
  await client.createLoop("体检", "周五早上空腹", "2026-05-01");
  await client.closeLoop(7);
  await client.worldAdd({ subject: "年糕", aliases: ["橘猫"], content: "年糕是一只橘猫" });
  await client.worldDelete(3);
  await client.search("橘猫 体检");

  assert.equal(requests[0].path, "/api/kernel");
  assert.equal(requests[0].method, "PUT");
  assert.deepEqual(JSON.parse(requests[0].body), { name: "小满", core: "自然克制", principles: ["不编造"] });

  assert.equal(requests[1].path, "/api/loops");
  assert.equal(requests[1].method, "POST");
  assert.deepEqual(JSON.parse(requests[1].body), { topic: "体检", summary: "周五早上空腹", due_date: "2026-05-01" });

  assert.equal(requests[2].path, "/api/loops/7/close");
  assert.equal(requests[2].method, "POST");
  assert.deepEqual(JSON.parse(requests[2].body), {});

  assert.equal(requests[3].path, "/api/world");
  assert.equal(requests[3].method, "POST");
  assert.deepEqual(JSON.parse(requests[3].body), { subject: "年糕", aliases: ["橘猫"], content: "年糕是一只橘猫" });

  assert.equal(requests[4].path, "/api/world/3");
  assert.equal(requests[4].method, "DELETE");
  assert.equal(requests[4].body, undefined);

  assert.equal(requests[5].path, `/api/search?q=${encodeURIComponent("橘猫 体检")}`);
  assert.equal(requests[5].method, "GET");
});

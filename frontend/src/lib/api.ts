export class ApiError extends Error {
  status: number;
  constructor(message: string, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface HealthData {
  ok: boolean;
  service: string;
  version?: string;
  keys_ready: boolean;
  auth_required: boolean;
  account_setup_required: boolean;
  legacy_data_available: boolean;
  first_run: boolean;
  keys?: SettingsStatus;
  layers?: { status: string; layers: Record<string, { status: string; detail: string }> };
}

export interface SettingsStatus {
  ready: boolean;
  chat_ready: boolean;
  embed_ready: boolean;
  vision_ready: boolean;
  amap_ready: boolean;
  tts_ready: boolean;
  managed_by_env: string[];
  editable: string[];
  values: Record<string, { set: boolean; source: string; masked?: string; value?: string }>;
  defaults: Record<string, string>;
}

export interface VoiceSample {
  user: string;
  assistant: string;
}

export interface KernelSnapshot {
  name: string;
  call_user: string;
  user_call_me: string;
  core: string;
  relationship: string;
  life_notes?: string;
  speech_style?: string;
  emotional_pattern?: string;
  principles: string[];
  voice_samples: VoiceSample[];
  greeting: string;
  has_avatar: boolean;
  updated_at: number;
}

export type Kernel = KernelSnapshot;

export type KernelUpdatePayload = Partial<
  Pick<
    KernelSnapshot,
    | "name"
    | "call_user"
    | "user_call_me"
    | "core"
    | "relationship"
    | "life_notes"
    | "speech_style"
    | "emotional_pattern"
    | "principles"
    | "voice_samples"
    | "greeting"
  >
>;

export type KernelUpdate = KernelUpdatePayload;

export type KernelDraft = Partial<KernelSnapshot>;

export type KernelParseMode = "parse" | "expand";

export interface OpenLoopItem {
  id: number;
  topic: string;
  summary: string;
  due_date?: string | null;
  status: string;
  updated_at: number;
}

export interface WorldEntry {
  id: number;
  subject: string;
  aliases: string[];
  content: string;
  text?: string;
  updated_at: number;
}

export interface MemoryItem {
  id: number;
  text: string;
  kind: "fact" | "constraint";
  ts: number;
  event_date?: string | null;
  hits?: number;
}

export interface SessionItem {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  message_count: number;
  active: boolean;
}

export interface ChatMessage {
  seq: number;
  role: "user" | "assistant";
  content: string;
  ts: number;
}

export interface MediaAttachment {
  id: string;
  kind: "image" | "video";
  mime: string;
  filename: string;
  size: number;
  previewUrl?: string;
}

export interface ClientLocation {
  lat: number;
  lon: number;
  city?: string;
}

export interface AppStateData {
  model: string;
  vision_model: string;
  kernel: KernelSnapshot;
  stats: { facts: number; constraints: number; missing_vec: number; session_messages: number; total_messages: number };
  constraints: MemoryItem[];
  open_loops: OpenLoopItem[];
  world: WorldEntry[];
  tools: {
    enabled: string[];
    amap_ready: boolean;
    amap_city: string;
    vision_ready: boolean;
    tts_enabled: boolean;
    tts_ready: boolean;
    geo_local_enabled: boolean;
  };
  memory_issues: Array<{ level: string; code: string; message: string }>;
  layers: Record<string, { status: string; detail: string }>;
  sessions: { current: string; items: SessionItem[] };
}

interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface ApiClientOptions {
  onUnauthorized?: () => void;
  storage?: StorageLike;
  fetchImpl?: typeof fetch;
}

export class ApiClient {
  identity: { mode: "" | "token" | "nickname"; value: string } = { mode: "", value: "" };
  username = "";
  private epoch = 0;
  private onUnauthorized: () => void;
  private storage: StorageLike;
  private fetchImpl: typeof fetch;

  constructor(options: (() => void) | ApiClientOptions = {}) {
    const opts: ApiClientOptions = typeof options === "function" ? { onUnauthorized: options } : options;
    this.onUnauthorized = opts.onUnauthorized || (() => {});
    this.storage = opts.storage || globalThis.localStorage;
    this.fetchImpl = opts.fetchImpl || globalThis.fetch.bind(globalThis);
  }

  setIdentity(mode: "token" | "nickname", value: string) {
    this.epoch++;
    this.identity = { mode, value: value.trim() };
    this.username = "";
  }

  restoreIdentity(): boolean {
    const token = this.storage.getItem("auth_token");
    const nickname = this.storage.getItem("user_id");
    if (token) {
      this.setIdentity("token", token);
      this.username = this.storage.getItem("auth_username") || "";
    } else if (nickname) {
      this.setIdentity("nickname", nickname);
    }
    return Boolean(this.identity.value);
  }

  persistIdentity() {
    const { mode, value } = this.identity;
    if (!value) return;
    this.storage.setItem(mode === "token" ? "auth_token" : "user_id", value);
    this.storage.removeItem(mode === "token" ? "user_id" : "auth_token");
    if (mode === "token" && this.username) this.storage.setItem("auth_username", this.username);
    else this.storage.removeItem("auth_username");
  }

  clearIdentity() {
    this.epoch++;
    this.identity = { mode: "", value: "" };
    this.username = "";
    this.storage.removeItem("auth_token");
    this.storage.removeItem("user_id");
    this.storage.removeItem("auth_username");
  }

  async request(
    path: string,
    opts: RequestInit & { anonymous?: boolean; suppressAuth?: boolean } = {},
  ): Promise<Response> {
    const { anonymous = false, suppressAuth = false, ...init } = opts;
    const headers = new Headers(init.headers);
    const epoch = this.epoch;
    if (!anonymous && this.identity.value) {
      if (this.identity.mode === "token") {
        headers.set("Authorization", `Bearer ${this.identity.value}`);
      } else {
        headers.set("X-User-Id", encodeURIComponent(this.identity.value));
        headers.set("X-User-Id-Encoding", "percent-encoded");
      }
    }
    let res: Response;
    try {
      res = await this.fetchImpl(path, { ...init, headers });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") throw err;
      throw new ApiError("无法连接到旧识后端，请确认服务已启动。");
    }
    if (res.status === 401) {
      if (!anonymous && epoch === this.epoch) {
        this.clearIdentity();
        if (!suppressAuth) this.onUnauthorized();
      }
      let msg = "登录状态已失效，请重新登录。";
      try {
        const d = await res.json();
        if (d && typeof d.detail === "string") msg = d.detail;
      } catch { /* ignore */ }
      throw new ApiError(msg, 401);
    }
    if (!res.ok) {
      let msg = `请求失败（HTTP ${res.status}）`;
      try {
        const d = await res.json();
        if (d && typeof d.detail === "string") msg = d.detail;
        else if (d && typeof d.message === "string") msg = d.message;
      } catch { /* ignore */ }
      throw new ApiError(msg, res.status);
    }
    return res;
  }

  async json<T = unknown>(
    path: string,
    opts: { method?: string; body?: unknown; anonymous?: boolean; suppressAuth?: boolean; signal?: AbortSignal } = {},
  ): Promise<T> {
    const headers = new Headers();
    let body: BodyInit | undefined;
    if (opts.body instanceof FormData) {
      body = opts.body;
    } else if (opts.body !== undefined) {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(opts.body);
    }
    const res = await this.request(path, {
      method: opts.method || "GET",
      headers,
      body,
      anonymous: opts.anonymous,
      suppressAuth: opts.suppressAuth,
      signal: opts.signal,
    });
    return res.json() as Promise<T>;
  }

  health() { return this.json<HealthData>("/api/healthz", { anonymous: true }); }
  async login(username: string, password: string, { setup = false, inheritDefault = false } = {}) {
    const body = setup ? { username, password, inherit_default: inheritDefault } : { username, password };
    const data = await this.json<{ access_token: string; username: string }>(
      setup ? "/api/auth/setup" : "/api/auth/login",
      { method: "POST", body, anonymous: true, suppressAuth: true },
    );
    this.setIdentity("token", data.access_token);
    this.username = data.username;
    this.persistIdentity();
    return data;
  }
  async me() {
    const data = await this.json<{ username: string }>("/api/auth/me");
    this.username = data.username;
    this.persistIdentity();
    return data;
  }
  async logout() {
    try {
      if (this.identity.mode === "token" && this.identity.value) {
        await this.json("/api/auth/logout", { method: "POST", body: {}, suppressAuth: true });
      }
    } finally {
      this.clearIdentity();
    }
  }
  legacyStatus() { return this.json<{ available: boolean; storage_uid: string }>("/api/auth/legacy"); }
  claimLegacy() { return this.json<{ claimed: boolean }>("/api/auth/legacy", { method: "POST" }); }

  state() { return this.json<AppStateData>("/api/state"); }
  settings() { return this.json<SettingsStatus>("/api/settings"); }
  saveSettings(values: Record<string, string>, clear: string[] = []) {
    return this.json<{ ok: boolean; message: string; keys: SettingsStatus }>("/api/settings", {
      method: "POST", body: { values, clear },
    });
  }
  testSettings(values: Record<string, string>) {
    return this.json<Record<string, { ok: boolean; message: string }>>("/api/settings/test", {
      method: "POST", body: { values },
    });
  }

  updateKernel(payload: KernelUpdatePayload) {
    return this.json<KernelSnapshot>("/api/kernel", { method: "PUT", body: payload });
  }
  parseKernelCard(rawText: string, mode: KernelParseMode = "parse") {
    return this.json<{ draft: KernelDraft; source: "json" | "llm" }>("/api/kernel/parse", {
      method: "POST",
      body: { raw_text: rawText, mode },
    });
  }
  clearChat() {
    return this.json<{ output: string }>("/api/clear", { method: "POST", body: {} });
  }
  async avatar(): Promise<Blob> {
    const res = await this.request("/api/kernel/avatar", { suppressAuth: true });
    return res.blob();
  }
  uploadAvatar(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return this.json<{ ok: boolean; has_avatar: boolean }>("/api/kernel/avatar", { method: "POST", body: fd });
  }

  chatStream(
    payload: { message: string; attachments?: string[]; location?: ClientLocation },
    signal?: AbortSignal,
  ): Promise<Response> {
    return this.request("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
  }

  async exportZip(): Promise<Blob> {
    const res = await this.request("/api/export");
    return res.blob();
  }

  uploadMedia(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return this.json<{ item: MediaAttachment }>("/api/media/upload", { method: "POST", body: fd });
  }

  createLoop(topic: string, summary: string, due_date?: string) {
    return this.json<{ item: OpenLoopItem }>("/api/loops", { method: "POST", body: { topic, summary, due_date } });
  }
  closeLoop(id: number) { return this.json(`/api/loops/${id}/close`, { method: "POST", body: {} }); }

  memories(kind = "") {
    const qs = kind ? `?kind=${encodeURIComponent(kind)}` : "";
    return this.json<{ items: MemoryItem[]; stats: AppStateData["stats"]; issues: AppStateData["memory_issues"] }>(`/api/memories${qs}`);
  }
  addMemory(text: string, kind: "fact" | "constraint") {
    return this.json("/api/memories", { method: "POST", body: { text, kind } });
  }
  deleteMemory(id: number) { return this.json(`/api/memories/${id}`, { method: "DELETE" }); }

  worldAdd(payload: { subject: string; aliases: string[]; content: string }) {
    return this.json<{ entry: WorldEntry }>("/api/world", { method: "POST", body: payload });
  }
  worldDelete(id: number) { return this.json(`/api/world/${id}`, { method: "DELETE" }); }
  seedWorld(): Promise<{ added: number; skipped: number; total: number; entries: WorldEntry[] }> {
    return this.json<{ added: number; skipped: number; total: number; entries: WorldEntry[] }>(
      "/api/world/seed",
      { method: "POST" },
    );
  }

  createSession(title = "") { return this.json<{ current: string; items: SessionItem[] }>("/api/sessions", { method: "POST", body: { title } }); }
  selectSession(id: string) { return this.json<{ current: string; items: SessionItem[]; messages: ChatMessage[] }>(`/api/sessions/${encodeURIComponent(id)}/select`, { method: "POST", body: {} }); }
  deleteSession(id: string) { return this.json<{ current: string; items: SessionItem[]; messages: ChatMessage[] }>(`/api/sessions/${encodeURIComponent(id)}`, { method: "DELETE" }); }
  sessionMessages(id: string) { return this.json<{ messages: ChatMessage[] }>(`/api/sessions/${encodeURIComponent(id)}/messages`); }
  deleteMessage(sessionId: string, seq: number) { return this.json(`/api/sessions/${encodeURIComponent(sessionId)}/messages/${seq}`, { method: "DELETE" }); }

  search(q: string) {
    return this.json<{
      query: string;
      memories: MemoryItem[];
      world: WorldEntry[];
      messages: Array<{ session: string; session_title: string; seq: number; role: string; content: string; ts: number }>;
    }>(`/api/search?q=${encodeURIComponent(q)}`);
  }
  feedback(note: string) { return this.json<{ output: string }>("/api/feedback", { method: "POST", body: { note } }); }
  command(cmd: string) { return this.json<{ output: string }>("/api/command", { method: "POST", body: { command: cmd } }); }
}

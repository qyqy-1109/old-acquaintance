import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Film,
  KeyRound,
  MapPin,
  MessageSquarePlus,
  Search,
  Send,
  Sparkles,
  TestTube2,
  Trash2,
  Volume2,
  X,
} from "lucide-react";
import type { ApiClient, SessionItem, SettingsStatus } from "@/lib/api";

interface ModalShellProps {
  open: boolean;
  title: string;
  subtitle?: string;
  maxWidth?: string;
  onClose: () => void;
  children: React.ReactNode;
}

export function ModalShell({
  open,
  title,
  subtitle,
  maxWidth = "max-w-xl",
  onClose,
  children,
}: ModalShellProps) {
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      const prev = previousFocusRef.current;
      previousFocusRef.current = null;
      if (prev && prev.isConnected) {
        window.requestAnimationFrame(() => prev.focus());
      }
    };
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          className="fixed inset-0 z-40 flex items-center justify-center bg-[#1c2422]/28 p-4 backdrop-blur-[6px]"
          onMouseDown={e => {
            if (e.target === e.currentTarget) onClose();
          }}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={title}
            initial={{ opacity: 0, scale: 0.97, y: 8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: 4 }}
            transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
            className={`glass-pill flex max-h-[86vh] w-full ${maxWidth} flex-col overflow-hidden rounded-[28px] !bg-[#fffdf9]/94`}
          >
            <div className="flex items-start justify-between gap-4 border-b border-line px-6 py-4.5">
              <div>
                <h2 className="font-serif text-xl text-ink">{title}</h2>
                {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="关闭弹窗"
                className="pressable rounded-full p-1.5 text-faint hover:bg-black/5 hover:text-ink"
              >
                <X className="size-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">{children}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/* ==================== 1. 设置弹窗（含独立视觉模型 / 高德 / TTS） ==================== */

interface SettingsModalProps {
  open: boolean;
  demo: boolean;
  api: ApiClient;
  onClose: () => void;
  onSaved: () => Promise<void>;
  onExitDemo?: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

const TEST_KEY_LABELS: Record<string, string> = {
  chat: "主对话模型",
  embed: "向量模型",
  vision: "视觉模型",
  amap: "高德服务",
  tts: "语音朗读",
};

function labelTestKey(k: string): string {
  return TEST_KEY_LABELS[k] || k;
}

const SETTING_FIELDS: Array<{
  section: string;
  accent: string;
  Icon: typeof KeyRound;
  items: Array<{ key: string; label: string; secret?: boolean; placeholder?: string; toggle?: boolean }>;
}> = [
  {
    section: "主对话与 Embedding 模型",
    accent: "text-celadon",
    Icon: KeyRound,
    items: [
      { key: "WB_API_KEY", label: "主模型 API Key", secret: true, placeholder: "sk-..." },
      { key: "WB_BASE_URL", label: "主模型 Base URL", placeholder: "https://api.xiaomimimo.com/v1" },
      { key: "WB_MODEL", label: "主对话模型名", placeholder: "mimo-v2.6-flash" },
      { key: "WB_EXTRACT_MODEL", label: "后台记忆提炼模型", placeholder: "留空同主模型" },
      { key: "WB_EMBED_API_KEY", label: "Embedding API Key（可选）", secret: true, placeholder: "留空复用主 Key" },
      { key: "WB_EMBED_BASE_URL", label: "Embedding Base URL" },
      { key: "WB_EMBED_MODEL", label: "Embedding 模型名" },
    ],
  },
  {
    section: "独立视觉模型（看图 · 一起看视频）",
    accent: "text-apricot-deep",
    Icon: Film,
    items: [
      { key: "WB_VISION_API_KEY", label: "视觉模型 API Key", secret: true, placeholder: "如 OpenAI / Qwen-VL / Gemini 兼容 Key" },
      { key: "WB_VISION_BASE_URL", label: "视觉模型 Base URL", placeholder: "https://..." },
      { key: "WB_VISION_MODEL", label: "视觉模型名", placeholder: "如 qwen-vl-max / gpt-4o-mini" },
    ],
  },
  {
    section: "位置 · 高德天气与周边",
    accent: "text-celadon-deep",
    Icon: MapPin,
    items: [
      { key: "WB_AMAP_KEY", label: "高德 Web 服务 Key", secret: true, placeholder: "用于实时天气与附近真实地点" },
      { key: "WB_AMAP_CITY", label: "兜底城市（未授权定位时）", placeholder: "如：杭州 / 北京" },
    ],
  },
  {
    section: "语音朗读（流式 TTS）",
    accent: "text-lotus-deep",
    Icon: Volume2,
    items: [
      { key: "WB_TTS_API_KEY", label: "TTS API Key", secret: true, placeholder: "Fish Audio / 兼容语音 Key" },
      { key: "WB_TTS_ENABLED", label: "启用流式语音朗读", toggle: true },
    ],
  },
];

const NON_SECRET_OPTIONAL_KEYS = new Set(
  SETTING_FIELDS.flatMap(g => g.items)
    .filter(item => !item.secret && !item.toggle)
    .map(item => item.key),
);

export function SettingsModal({
  open,
  demo,
  api,
  onClose,
  onSaved,
  onExitDemo,
  onNotify,
}: SettingsModalProps) {
  const [status, setStatus] = useState<SettingsStatus | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);
  const initialSetNonSecretRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!open || demo) return;
    setLoading(true);
    setTestResult(null);
    api
      .settings()
      .then(s => {
        setStatus(s);
        const initial: Record<string, string> = {};
        const initiallySet = new Set<string>();
        for (const [k, info] of Object.entries(s.values || {})) {
          if (info.value) {
            initial[k] = info.value;
            if (NON_SECRET_OPTIONAL_KEYS.has(k) && info.source !== "env") {
              initiallySet.add(k);
            }
          }
        }
        initialSetNonSecretRef.current = initiallySet;
        setForm(initial);
      })
      .catch(err => onNotify(err instanceof Error ? err.message : "读取设置失败", "err"))
      .finally(() => setLoading(false));
  }, [open, demo, api, onNotify]);

  function collectUpdates(): { values: Record<string, string>; clear: string[] } {
    const values: Record<string, string> = {};
    const clear: string[] = [];
    for (const [k, v] of Object.entries(form)) {
      if (v.trim()) values[k] = v.trim();
    }
    for (const k of initialSetNonSecretRef.current) {
      const envLocked = status?.values?.[k]?.source === "env";
      if (!envLocked && !(form[k] ?? "").trim()) {
        clear.push(k);
      }
    }
    return { values, clear };
  }

  async function handleTest() {
    setTesting(true);
    setTestResult(null);
    try {
      const { values } = collectUpdates();
      const res = await api.testSettings(values);
      const entries = Object.entries(res);
      const allOk = entries.length > 0 && entries.every(([, v]) => v.ok);
      const text = entries
        .map(([k, v]) => `${labelTestKey(k)}：${v.ok ? "连通" : v.message}`)
        .join(" · ");
      setTestResult({ ok: allOk, text: text || "未检测到可测试配置" });
    } catch (err) {
      setTestResult({ ok: false, text: err instanceof Error ? err.message : "连接测试失败" });
    } finally {
      setTesting(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (demo) {
      onNotify("演示模式下不会写入真实配置", "err");
      return;
    }
    setSaving(true);
    try {
      const { values, clear } = collectUpdates();
      const res = await api.saveSettings(values, clear);
      onNotify(res.message || "设置已保存", "ok");
      await onSaved();
      onClose();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "保存失败", "err");
    } finally {
      setSaving(false);
    }
  }

  return (
    <ModalShell
      open={open}
      onClose={onClose}
      title="模型与感官设置"
      subtitle="密钥保存在本地 DATA_DIR/settings.json；环境变量注入项自动只读保护。"
      maxWidth="max-w-2xl"
    >
      {demo ? (
        <div className="space-y-4 py-6 text-center">
          <p className="mx-auto max-w-sm text-xs leading-6 text-muted">
            当前是只读演示模式，退出演示后即可回到引导页填入真实的对话模型、视觉与高德 Key。
          </p>
          {onExitDemo && (
            <button
              type="button"
              onClick={onExitDemo}
              className="pressable inline-flex items-center gap-1.5 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-[0_8px_20px_-6px_rgba(61,143,125,0.55)] hover:brightness-105"
            >
              <KeyRound className="size-3.5" />
              <span>退出演示，去配置真实模型</span>
              <ArrowRight className="size-3.5" />
            </button>
          )}
        </div>
      ) : loading ? (
        <p className="py-10 text-center text-xs text-faint">正在读取当前配置…</p>
      ) : (
        <form onSubmit={handleSave} className="space-y-6">
          {SETTING_FIELDS.map(group => {
            const Icon = group.Icon;
            return (
              <section key={group.section} className="space-y-3">
                <h3 className="flex items-center gap-2 text-xs font-semibold text-ink">
                  <Icon className={`size-3.5 ${group.accent}`} />
                  <span>{group.section}</span>
                </h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  {group.items.map(item => {
                    const meta = status?.values?.[item.key];
                    const envLocked = meta?.source === "env";

                    if (item.toggle) {
                      const rawVal = (form[item.key] ?? meta?.value ?? "0").trim().toLowerCase();
                      const checked = rawVal === "1" || rawVal === "true" || rawVal === "yes" || rawVal === "on";
                      return (
                        <div
                          key={item.key}
                          className="flex items-center justify-between gap-3 rounded-xl border border-line bg-white/70 px-3.5 py-2.5"
                        >
                          <div className="min-w-0">
                            <p className="text-[11.5px] font-medium text-ink">{item.label}</p>
                            <p className="mt-0.5 text-[10.5px] text-faint">
                              {envLocked ? "env 托管" : checked ? "已启用，流式回复时自动播音" : "已关闭"}
                            </p>
                          </div>
                          <button
                            type="button"
                            role="switch"
                            aria-checked={checked}
                            aria-label={item.label}
                            disabled={envLocked}
                            onClick={() =>
                              setForm(prev => ({
                                ...prev,
                                [item.key]: checked ? "0" : "1",
                              }))
                            }
                            className={`pressable relative inline-flex h-6 w-11 shrink-0 items-center rounded-full p-0.5 transition-colors disabled:opacity-50 ${
                              checked ? "bg-celadon" : "bg-ink/15"
                            }`}
                          >
                            <span
                              className={`size-5 rounded-full bg-white shadow-xs transition-transform duration-200 ${
                                checked ? "translate-x-5" : "translate-x-0"
                              }`}
                            />
                          </button>
                        </div>
                      );
                    }

                    const placeholder = meta?.set && item.secret
                      ? `已配置（${meta.masked || "****"}），留空保持不变`
                      : item.placeholder || status?.defaults?.[item.key] || "";
                    return (
                      <label key={item.key} className="block text-[11.5px] text-muted">
                        <span className="flex items-center justify-between gap-2">
                          <span>{item.label}</span>
                          {envLocked && (
                            <span className="rounded bg-paper-warm px-1.5 py-0.5 text-[10px] text-faint">
                              env 托管
                            </span>
                          )}
                        </span>
                        <input
                          type={item.secret ? "password" : "text"}
                          disabled={envLocked}
                          value={form[item.key] ?? ""}
                          onChange={e => setForm(prev => ({ ...prev, [item.key]: e.target.value }))}
                          placeholder={placeholder}
                          autoComplete="off"
                          className="mt-1 w-full rounded-xl border border-line bg-white/80 px-3 py-2 text-xs text-ink focus:border-celadon/60 disabled:bg-paper-warm/70 disabled:text-faint"
                        />
                      </label>
                    );
                  })}
                </div>
              </section>
            );
          })}

          {testResult && (
            <p
              className={`flex items-start gap-1.5 rounded-2xl px-3.5 py-2.5 text-xs ${
                testResult.ok
                  ? "bg-celadon-soft/80 text-celadon-deep"
                  : "bg-lotus-soft/85 text-lotus-deep"
              }`}
            >
              {testResult.ok ? (
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" />
              ) : (
                <AlertCircle className="mt-0.5 size-3.5 shrink-0" />
              )}
              <span>{testResult.text}</span>
            </p>
          )}

          <div className="flex items-center justify-end gap-2.5 border-t border-line pt-4">
            <button
              type="button"
              disabled={testing || saving}
              onClick={handleTest}
              className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white/80 px-4 py-2 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-50"
            >
              <TestTube2 className="size-3.5 text-celadon" />
              <span>{testing ? "测试中…" : "测试连通"}</span>
            </button>
            <button
              type="submit"
              disabled={saving || testing}
              className="pressable inline-flex items-center gap-1.5 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-2 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-50"
            >
              <span>{saving ? "保存中…" : "保存生效"}</span>
            </button>
          </div>
        </form>
      )}
    </ModalShell>
  );
}

/* ==================== 2. 会话管理弹窗 ==================== */

interface SessionsModalProps {
  open: boolean;
  demo: boolean;
  sessions: SessionItem[];
  currentId: string;
  onClose: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
  onCreate: (title: string) => Promise<void>;
  onSelect: (id: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

export function SessionsModal({
  open,
  demo,
  sessions,
  currentId,
  onClose,
  onNotify,
  onCreate,
  onSelect,
  onDelete,
}: SessionsModalProps) {
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <ModalShell open={open} onClose={onClose} title="对话会话" subtitle="按话题分开聊，长期记忆与世界书跨会话共享。">
      <form
        onSubmit={async e => {
          e.preventDefault();
          if (demo || busy) return;
          setBusy(true);
          try {
            await onCreate(title.trim());
            setTitle("");
            onClose();
          } catch (err) {
            onNotify(err instanceof Error ? err.message : "创建会话失败", "err");
          } finally {
            setBusy(false);
          }
        }}
        className="mb-4 flex gap-2"
      >
        <input
          value={title}
          disabled={demo || busy}
          onChange={e => setTitle(e.target.value)}
          placeholder="新建会话标题（留空默认命名）"
          className="min-w-0 flex-1 rounded-xl border border-line bg-white/80 px-3.5 py-2 text-xs text-ink focus:border-celadon/60"
        />
        <button
          type="submit"
          disabled={demo || busy}
          className="pressable inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-celadon px-3.5 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
        >
          <MessageSquarePlus className="size-3.5" />
          <span>{busy ? "处理中…" : "新开一段"}</span>
        </button>
      </form>

      <div className="divide-y divide-line">
        {sessions.map(s => {
          const active = s.id === currentId || s.active;
          return (
            <div key={s.id} className="flex items-center justify-between gap-3 py-3">
              <button
                type="button"
                disabled={demo || busy}
                onClick={async () => {
                  if (busy) return;
                  setBusy(true);
                  try {
                    await onSelect(s.id);
                    onClose();
                  } catch (err) {
                    onNotify(err instanceof Error ? err.message : "切换会话失败", "err");
                  } finally {
                    setBusy(false);
                  }
                }}
                className="min-w-0 flex-1 text-left disabled:opacity-60"
              >
                <p className={`truncate text-sm ${active ? "font-semibold text-celadon-deep" : "text-ink"}`}>
                  {s.title || "默认对话"}
                  {active && (
                    <span className="ml-2 rounded-full bg-celadon-soft px-2 py-0.5 text-[10px] font-medium text-celadon-deep">
                      当前
                    </span>
                  )}
                </p>
                <p className="mt-0.5 text-[11px] text-faint">{s.message_count} 条消息</p>
              </button>
              {sessions.length > 1 && !demo && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    if (busy) return;
                    setBusy(true);
                    try {
                      await onDelete(s.id);
                    } catch (err) {
                      onNotify(err instanceof Error ? err.message : "删除会话失败", "err");
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="pressable rounded-lg p-1.5 text-faint hover:bg-lotus-soft hover:text-lotus-deep disabled:opacity-40"
                  title="删除此会话"
                  aria-label={`删除会话 ${s.title || "默认对话"}`}
                >
                  <Trash2 className="size-3.5" />
                </button>
              )}
            </div>
          );
        })}
      </div>
    </ModalShell>
  );
}

/* ==================== 3. 全局搜索弹窗 ==================== */

interface SearchModalProps {
  open: boolean;
  demo: boolean;
  api: ApiClient;
  onClose: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
  onJumpSession: (sessionId: string) => Promise<void>;
}

export function SearchModal({ open, demo, api, onClose, onNotify, onJumpSession }: SearchModalProps) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [jumping, setJumping] = useState(false);
  const [result, setResult] = useState<Awaited<ReturnType<ApiClient["search"]>> | null>(null);

  async function runSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim() || demo || loading) return;
    setLoading(true);
    try {
      setResult(await api.search(query.trim()));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "检索失败", "err");
    } finally {
      setLoading(false);
    }
  }

  return (
    <ModalShell open={open} onClose={onClose} title="搜索旧事与设定" subtitle="同时检索长期记忆、世界书与历史聊天记录。">
      <form onSubmit={runSearch} className="flex gap-2">
        <input
          value={query}
          disabled={demo}
          onChange={e => setQuery(e.target.value)}
          placeholder={demo ? "演示模式暂不支持搜索" : "输入关键词…"}
          autoFocus
          className="min-w-0 flex-1 rounded-xl border border-line bg-white/80 px-3.5 py-2 text-xs text-ink focus:border-celadon/60"
        />
        <button
          type="submit"
          disabled={demo || loading || !query.trim()}
          className="pressable inline-flex items-center gap-1.5 rounded-xl bg-celadon px-4 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
        >
          <Search className="size-3.5" />
          <span>{loading ? "检索中…" : "搜索"}</span>
        </button>
      </form>

      {result && (
        <div className="mt-5 space-y-5 text-xs">
          {result.memories.length > 0 && (
            <div>
              <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-celadon-deep">
                <Sparkles className="size-3.5" />
                <span>长期记忆（{result.memories.length}）</span>
              </h4>
              <div className="space-y-1.5">
                {result.memories.map(m => (
                  <p key={m.id} className="rounded-xl bg-white/75 px-3 py-2 text-ink">
                    {m.text}
                  </p>
                ))}
              </div>
            </div>
          )}

          {result.world.length > 0 && (
            <div>
              <h4 className="mb-2 font-semibold text-wisteria-deep">世界书（{result.world.length}）</h4>
              <div className="space-y-1.5">
                {result.world.map(w => (
                  <div key={w.id} className="rounded-xl bg-white/75 px-3 py-2">
                    <span className="font-medium text-ink">{w.subject}：</span>
                    <span className="text-muted">{w.content || w.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.messages.length > 0 && (
            <div>
              <h4 className="mb-2 font-semibold text-apricot-deep">历史对话（{result.messages.length}）</h4>
              <div className="space-y-1.5">
                {result.messages.map((m, i) => (
                  <button
                    key={`${m.session}-${m.seq}-${i}`}
                    type="button"
                    disabled={jumping}
                    onClick={async () => {
                      if (jumping) return;
                      setJumping(true);
                      try {
                        await onJumpSession(m.session);
                        onClose();
                      } catch (err) {
                        onNotify(err instanceof Error ? err.message : "跳转会话失败", "err");
                      } finally {
                        setJumping(false);
                      }
                    }}
                    className="pressable block w-full rounded-xl bg-white/75 px-3 py-2 text-left hover:bg-celadon-soft/60 disabled:opacity-60"
                  >
                    <p className="text-[10.5px] text-faint">
                      {m.session_title} · {m.role === "user" ? "我" : "旧识"}
                    </p>
                    <p className="mt-0.5 line-clamp-2 text-ink">{m.content}</p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {result.memories.length === 0 && result.world.length === 0 && result.messages.length === 0 && (
            <p className="py-8 text-center text-faint">没有找到与「{result.query}」相关的内容。</p>
          )}
        </div>
      )}
    </ModalShell>
  );
}

/* ==================== 4. 反馈留证弹窗 ==================== */

interface FeedbackModalProps {
  open: boolean;
  onClose: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
  onSubmit: (note: string) => Promise<void>;
}

export function FeedbackModal({ open, onClose, onNotify, onSubmit }: FeedbackModalProps) {
  const [note, setNote] = useState("");
  const [sending, setSending] = useState(false);

  return (
    <ModalShell
      open={open}
      onClose={onClose}
      title="记录一笔反馈"
      subtitle="会附带当前对话上下文写入本地 feedback.jsonl，方便后续复盘调优。"
      maxWidth="max-w-md"
    >
      <form
        onSubmit={async e => {
          e.preventDefault();
          if (!note.trim() || sending) return;
          setSending(true);
          try {
            await onSubmit(note.trim());
            setNote("");
            onClose();
          } catch (err) {
            if (err instanceof Error && err.message !== "readonly") {
              onNotify(err.message || "反馈记录失败", "err");
            }
          } finally {
            setSending(false);
          }
        }}
        className="space-y-4"
      >
        <textarea
          rows={4}
          value={note}
          onChange={e => setNote(e.target.value)}
          placeholder="比如：这一轮语气有点太客气了 / 某条事实召回很准确…"
          className="w-full resize-none rounded-2xl border border-line bg-white/80 p-3.5 text-xs leading-6 text-ink focus:border-celadon/60"
        />
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={sending || !note.trim()}
            className="pressable inline-flex items-center gap-1.5 rounded-full bg-celadon px-5 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
          >
            <Send className="size-3.5" />
            <span>{sending ? "保存中…" : "记下来"}</span>
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

/* ==================== 5. 旧数据无损接管弹窗 ==================== */

interface LegacyClaimModalProps {
  open: boolean;
  onClose: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
  onClaim: () => Promise<void>;
}

export function LegacyClaimModal({ open, onClose, onNotify, onClaim }: LegacyClaimModalProps) {
  const [busy, setBusy] = useState(false);
  return (
    <ModalShell
      open={open}
      onClose={onClose}
      title="发现本机历史记忆"
      subtitle="检测到默认数据目录中有可接管的旧对话、记忆或世界书。"
      maxWidth="max-w-md"
    >
      <p className="text-xs leading-6 text-muted">
        接管会只读迁移到当前账号的 V2 数据库中，原文件保持完整不被破坏。如果你希望从空白开始，可以直接跳过。
      </p>
      <div className="mt-5 flex justify-end gap-2.5">
        <button
          type="button"
          disabled={busy}
          onClick={onClose}
          className="pressable rounded-full border border-line bg-white/80 px-4 py-2 text-xs text-muted hover:text-ink disabled:opacity-50"
        >
          先不了
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={async () => {
            if (busy) return;
            setBusy(true);
            try {
              await onClaim();
              onClose();
            } catch (err) {
              onNotify(err instanceof Error ? err.message : "接管历史数据失败", "err");
            } finally {
              setBusy(false);
            }
          }}
          className="pressable rounded-full bg-celadon px-5 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-50"
        >
          {busy ? "接管中…" : "无损接管历史数据"}
        </button>
      </div>
    </ModalShell>
  );
}

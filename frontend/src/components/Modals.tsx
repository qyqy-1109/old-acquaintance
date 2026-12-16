import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Database,
  Download,
  Film,
  HeartPulse,
  History,
  KeyRound,
  LogOut,
  MapPin,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  TestTube2,
  Trash2,
  UserRound,
  Volume2,
  X,
} from "lucide-react";
import type { ApiClient, AppStateData, SettingsStatus } from "@/lib/api";
import { LAYER_LABELS, formatChatTimestamp, labelTestKey } from "@/lib/labels";

interface ModalShellProps {
  open: boolean;
  title: string;
  subtitle?: string;
  maxWidth?: string;
  onClose: () => void;
  children: React.ReactNode;
}

function ModalShell({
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
          className="fixed inset-0 z-40 flex items-end justify-center bg-[#1c2422]/28 p-0 backdrop-blur-[6px] sm:items-center sm:p-4"
          onPointerDown={e => {
            if (e.target === e.currentTarget) onClose();
          }}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={title}
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.98 }}
            transition={{ duration: 0.24, ease: [0.23, 1, 0.32, 1] }}
            className={`glass-pill flex max-h-[88dvh] w-full ${maxWidth} flex-col overflow-hidden rounded-t-[28px] rounded-b-none !bg-[#fffdf9]/95 sm:max-h-[85vh] sm:rounded-[28px]`}
          >
            <div className="mx-auto mt-2.5 h-1 w-10 shrink-0 rounded-full bg-ink/15 sm:hidden" aria-hidden="true" />
            <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-3.5 sm:px-6 sm:py-4.5">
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
            <div className="touch-scroll min-h-0 flex-1 overflow-y-auto px-5 pt-4 pb-[calc(1.25rem+env(safe-area-inset-bottom))] sm:px-6 sm:py-5">
              {children}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/* ==================== 1. 设置弹窗（3 分页：模型与感官 / 数据与健康 / 账号与反馈） ==================== */

type SettingsTab = "models" | "data" | "account";

interface SettingsModalProps {
  open: boolean;
  demo: boolean;
  authRequired: boolean;
  userLabel: string;
  legacyAvailable: boolean;
  stateData: AppStateData | null;
  api: ApiClient;
  onClose: () => void;
  onSaved: () => Promise<void>;
  onAudit: () => Promise<void>;
  onExportZip: () => Promise<void>;
  onClearChat: () => Promise<void>;
  onSelectArchiveSession?: (id: string) => Promise<void>;
  onDeleteArchiveSession?: (id: string) => Promise<void>;
  onOpenLegacy: () => void;
  onSubmitFeedback: (note: string) => Promise<void>;
  onLogout: () => Promise<void>;
  onExitDemo?: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

const SETTINGS_TABS: Array<{ id: SettingsTab; label: string; Icon: typeof KeyRound }> = [
  { id: "models", label: "模型与感官", Icon: KeyRound },
  { id: "data", label: "数据与健康", Icon: Database },
  { id: "account", label: "账号与反馈", Icon: UserRound },
];

const SETTING_FIELDS: Array<{
  section: string;
  accent: string;
  Icon: typeof KeyRound;
  items: Array<{
    key: string;
    label: string;
    secret?: boolean;
    placeholder?: string;
    toggle?: boolean;
    onDesc?: string;
    offDesc?: string;
  }>;
}> = [
  {
    section: "主对话与 Embedding 模型",
    accent: "text-celadon",
    Icon: KeyRound,
    items: [
      { key: "WB_API_KEY", label: "主模型 API Key", secret: true, placeholder: "sk-..." },
      { key: "WB_BASE_URL", label: "主模型 Base URL" },
      { key: "WB_MODEL", label: "主对话模型名" },
      { key: "WB_EXTRACT_MODEL", label: "后台记忆提炼模型", placeholder: "留空同主模型" },
      { key: "WB_EMBED_API_KEY", label: "Embedding API Key", secret: true, placeholder: "必填：Embedding 向量服务 API Key" },
      { key: "WB_EMBED_BASE_URL", label: "Embedding Base URL" },
      { key: "WB_EMBED_MODEL", label: "Embedding 模型名" },
      {
        key: "WB_SYSTEM_IN_USER",
        label: "兼容吞 system 的代理/反代",
        toggle: true,
        onDesc: "已开启，角色设定自动折入首轮对话",
        offDesc: "已关闭（标准接口无需开启）",
      },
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
      { key: "WB_TTS_API_KEY", label: "TTS API Key", secret: true, placeholder: "DashScope / Qwen Audio 语音 Key（留空复用 Embedding Key）" },
      {
        key: "WB_TTS_ENABLED",
        label: "启用流式语音朗读",
        toggle: true,
        onDesc: "已启用，流式回复时自动播音",
        offDesc: "已关闭",
      },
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
  authRequired,
  userLabel,
  legacyAvailable,
  stateData,
  api,
  onClose,
  onSaved,
  onAudit,
  onExportZip,
  onClearChat,
  onSelectArchiveSession,
  onDeleteArchiveSession,
  onOpenLegacy,
  onSubmitFeedback,
  onLogout,
  onExitDemo,
  onNotify,
}: SettingsModalProps) {
  const [tab, setTab] = useState<SettingsTab>("models");

  // Tab 1: 模型与感官
  const [status, setStatus] = useState<SettingsStatus | null>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);
  const initialSetNonSecretRef = useRef<Set<string>>(new Set());

  // Tab 2: 数据与健康
  const [auditing, setAuditing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [clearing, setClearing] = useState(false);

  // Tab 3: 账号与反馈
  const [feedbackNote, setFeedbackNote] = useState("");
  const [sendingFeedback, setSendingFeedback] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => {
    if (!open) {
      setConfirmClear(false);
      return;
    }
    if (demo) return;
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

  const issues = stateData?.memory_issues || [];
  const layers = stateData?.layers || {};
  const archiveSessions = stateData?.sessions?.items || [];
  const currentSessionId = stateData?.sessions?.current || "";
  const [switchingArchiveId, setSwitchingArchiveId] = useState<string | null>(null);
  const [confirmDeleteArchiveId, setConfirmDeleteArchiveId] = useState<string | null>(null);

  return (
    <ModalShell
      open={open}
      onClose={onClose}
      title="设置"
      subtitle="模型连接、数据备份、系统健康与账号管理都收在这里。"
      maxWidth="max-w-2xl"
    >
      {/* 顶部 3 分页切换胶囊 */}
      <div className="mb-5 inline-flex flex-wrap items-center gap-1 rounded-full bg-paper-warm/90 p-1">
        {SETTINGS_TABS.map(({ id, label, Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`pressable relative inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs ${
                active ? "font-medium text-celadon-deep" : "text-muted hover:text-ink"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="settings-tab-pill"
                  transition={{ type: "spring", duration: 0.3, bounce: 0 }}
                  className="absolute inset-0 rounded-full bg-white shadow-xs"
                />
              )}
              <Icon className="relative z-10 size-3.5" />
              <span className="relative z-10">{label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab 1: 模型与感官 */}
      {tab === "models" && (
        demo ? (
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
            <p className="text-[11px] text-faint">
              密钥保存在本地 DATA_DIR/settings.json；环境变量注入项自动只读保护。
            </p>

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
                        const rawVal = (form[item.key] || meta?.value || status?.defaults?.[item.key] || "0")
                          .trim()
                          .toLowerCase();
                        const checked = rawVal === "1" || rawVal === "true" || rawVal === "yes" || rawVal === "on";
                        return (
                          <div
                            key={item.key}
                            className="flex items-center justify-between gap-3 rounded-xl border border-line bg-white/70 px-3.5 py-2.5"
                          >
                            <div className="min-w-0">
                              <p className="text-[11.5px] font-medium text-ink">{item.label}</p>
                              <p className="mt-0.5 text-[10.5px] text-faint">
                                {envLocked ? "env 托管" : checked ? (item.onDesc || "已开启") : (item.offDesc || "已关闭")}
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
        )
      )}

      {/* Tab 2: 数据与健康 */}
      {tab === "data" && (
        <div className="space-y-5">
          {/* 4 层运行健康与离线体检 */}
          <section className="space-y-3 rounded-2xl border border-line bg-white/65 p-4.5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <HeartPulse className="size-3.5 text-celadon" />
                  <span>运行健康状态</span>
                </h3>
                <p className="mt-0.5 text-[11px] text-faint">检查本地数据库、向量索引与感官工具是否工作正常。</p>
              </div>
              <button
                type="button"
                disabled={auditing}
                onClick={async () => {
                  if (auditing) return;
                  setAuditing(true);
                  try {
                    await onAudit();
                  } finally {
                    setAuditing(false);
                  }
                }}
                className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-3.5 py-1.5 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-50"
              >
                <HeartPulse className="size-3.5 text-celadon" />
                <span>{auditing ? "体检中…" : "离线体检"}</span>
              </button>
            </div>

            {issues.length > 0 && (
              <div className="space-y-2 pt-1">
                {issues.map((iss, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-2 rounded-xl border border-lotus/25 bg-lotus-soft/85 px-3 py-2 text-xs text-lotus-deep"
                  >
                    <ShieldAlert className="size-3.5 shrink-0" />
                    <span>{iss.message}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="grid gap-2.5 pt-1 sm:grid-cols-2">
              {Object.entries(layers).map(([key, info]) => (
                <div key={key} className="rounded-xl border border-line/80 bg-white/80 px-3.5 py-2.5 text-xs">
                  <p className="text-[11px] text-faint">{LAYER_LABELS[key] || key}</p>
                  <p className="mt-1 font-medium text-ink">
                    <span
                      className={`mr-1.5 inline-block size-1.5 rounded-full ${
                        info.status === "degraded" ? "bg-lotus-deep" : "bg-celadon"
                      }`}
                    />
                    {info.detail || info.status}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* 备份导出 */}
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-white/65 p-4.5">
            <div>
              <h3 className="text-xs font-semibold text-ink">导出数据备份 (ZIP)</h3>
              <p className="mt-0.5 text-[11px] text-faint">把聊天记录、回忆、共同小本本和她的档案打包下载到本地保存。</p>
            </div>
            <button
              type="button"
              disabled={exporting || demo}
              onClick={async () => {
                if (exporting) return;
                setExporting(true);
                try {
                  await onExportZip();
                } finally {
                  setExporting(false);
                }
              }}
              className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-4 py-2 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-45"
            >
              <Download className="size-3.5 text-celadon" />
              <span>{exporting ? "打包中…" : "导出备份"}</span>
            </button>
          </section>

          {/* 早期多会话存档（仅当数据库存在多条历史会话时才出现，单时间线用户零打扰） */}
          {archiveSessions.length > 1 && !demo && (
            <section className="space-y-3 rounded-2xl border border-line bg-white/65 p-4.5">
              <div>
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <History className="size-3.5 text-celadon" />
                  <span>早期多会话存档（共 {archiveSessions.length} 段）</span>
                </h3>
                <p className="mt-0.5 text-[11px] text-faint">
                  当前聊天和回忆检索只对应标记为「当前主线」的那一段；可切回查看旧记录或清理不再需要的旧段。
                </p>
              </div>
              <div className="space-y-2">
                {archiveSessions.map(sess => {
                  const isCurrent = sess.id === currentSessionId || sess.active;
                  const busy = switchingArchiveId === sess.id;
                  return (
                    <div
                      key={sess.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-line/80 bg-white/85 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink">
                          {sess.title || sess.id}
                          {isCurrent && (
                            <span className="ml-2 rounded-full bg-celadon-soft px-2 py-0.5 text-[10px] font-normal text-celadon-deep">
                              当前主线
                            </span>
                          )}
                        </p>
                        <p className="mt-0.5 text-[10.5px] text-faint">{sess.message_count} 条消息</p>
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {!isCurrent && onSelectArchiveSession && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={async () => {
                              setSwitchingArchiveId(sess.id);
                              try {
                                await onSelectArchiveSession(sess.id);
                                onClose();
                              } finally {
                                setSwitchingArchiveId(null);
                              }
                            }}
                            className="pressable rounded-full border border-line bg-white px-2.5 py-1 text-[11px] text-ink hover:border-celadon/40 disabled:opacity-50"
                          >
                            {busy ? "切换中…" : "设为主线"}
                          </button>
                        )}
                        {!isCurrent && onDeleteArchiveSession && (
                          confirmDeleteArchiveId === sess.id ? (
                            <>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => setConfirmDeleteArchiveId(null)}
                                className="pressable rounded-full border border-line bg-white px-2.5 py-1 text-[11px] text-muted hover:text-ink disabled:opacity-50"
                              >
                                算了
                              </button>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={async () => {
                                  setSwitchingArchiveId(sess.id);
                                  try {
                                    await onDeleteArchiveSession(sess.id);
                                    setConfirmDeleteArchiveId(null);
                                  } finally {
                                    setSwitchingArchiveId(null);
                                  }
                                }}
                                className="pressable rounded-full bg-lotus-deep px-2.5 py-1 text-[11px] font-medium text-white hover:brightness-105 disabled:opacity-50"
                              >
                                {busy ? "删除中…" : "确认删除"}
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => setConfirmDeleteArchiveId(sess.id)}
                              className="pressable rounded-full border border-lotus/30 bg-white px-2.5 py-1 text-[11px] text-lotus-deep hover:bg-lotus-soft disabled:opacity-50"
                            >
                              删除
                            </button>
                          )
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* 旧数据接管提示（仅当检测到可接管旧数据时出现） */}
          {legacyAvailable && !demo && (
            <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-apricot/30 bg-apricot-soft/55 p-4.5">
              <div>
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <History className="size-3.5 text-apricot-deep" />
                  <span>检测到本机旧数据</span>
                </h3>
                <p className="mt-0.5 text-[11px] text-muted">可以把之前本机留下的聊天与回忆无损接管到当前账号。</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onOpenLegacy();
                }}
                className="pressable rounded-full bg-apricot px-4 py-1.5 text-xs font-medium text-white hover:brightness-105"
              >
                查看并接管
              </button>
            </section>
          )}

          {/* 清空当前聊天记录（重新开始，带二次确认） */}
          <section className="rounded-2xl border border-lotus/25 bg-lotus-soft/45 p-4.5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-xs font-semibold text-lotus-deep">清空当前聊天记录（重新开始）</h3>
                <p className="mt-0.5 text-[11px] text-muted">
                  清掉当前聊天界面里的消息，从空白重新聊；她记得的你和共同小本本仍会保留。
                </p>
              </div>
              {!confirmClear ? (
                <button
                  type="button"
                  disabled={demo}
                  onClick={() => setConfirmClear(true)}
                  className="pressable inline-flex items-center gap-1.5 rounded-full border border-lotus/35 bg-white/90 px-4 py-1.5 text-xs font-medium text-lotus-deep hover:bg-lotus-soft disabled:opacity-45"
                >
                  <Trash2 className="size-3.5" />
                  <span>清空记录</span>
                </button>
              ) : (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={clearing}
                    onClick={() => setConfirmClear(false)}
                    className="pressable rounded-full border border-line bg-white px-3.5 py-1.5 text-xs text-muted hover:text-ink"
                  >
                    算了
                  </button>
                  <button
                    type="button"
                    disabled={clearing}
                    onClick={async () => {
                      if (clearing) return;
                      setClearing(true);
                      try {
                        await onClearChat();
                        setConfirmClear(false);
                        onClose();
                      } finally {
                        setClearing(false);
                      }
                    }}
                    className="pressable rounded-full bg-lotus-deep px-4 py-1.5 text-xs font-medium text-white hover:brightness-105 disabled:opacity-50"
                  >
                    {clearing ? "清空中…" : "确认清空"}
                  </button>
                </div>
              )}
            </div>
          </section>
        </div>
      )}

      {/* Tab 3: 账号与反馈 */}
      {tab === "account" && (
        <div className="space-y-5">
          {/* 记录一笔反馈 */}
          <form
            onSubmit={async e => {
              e.preventDefault();
              if (!feedbackNote.trim() || sendingFeedback) return;
              setSendingFeedback(true);
              try {
                await onSubmitFeedback(feedbackNote.trim());
                setFeedbackNote("");
              } catch {
                // 错误已由上层提示
              } finally {
                setSendingFeedback(false);
              }
            }}
            className="space-y-3 rounded-2xl border border-line bg-white/65 p-4.5"
          >
            <div>
              <h3 className="text-xs font-semibold text-ink">记录一笔反馈</h3>
              <p className="mt-0.5 text-[11px] text-faint">
                如果某一轮她说话语气不对味，或哪里特别好，可以顺手记下来方便复盘调优。
              </p>
            </div>
            <textarea
              rows={3}
              value={feedbackNote}
              disabled={demo || sendingFeedback}
              onChange={e => setFeedbackNote(e.target.value)}
              placeholder={demo ? "演示模式下不会写入本地记录" : "比如：刚才这句语气太客气了 / 记住了我爱喝桂花拿铁很自然…"}
              className="w-full resize-none rounded-xl border border-line bg-white/85 p-3 text-xs leading-6 text-ink focus:border-celadon/60 disabled:opacity-60"
            />
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={demo || sendingFeedback || !feedbackNote.trim()}
                className="pressable inline-flex items-center gap-1.5 rounded-full bg-celadon px-4 py-1.5 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
              >
                <Send className="size-3.5" />
                <span>{sendingFeedback ? "保存中…" : "记下来"}</span>
              </button>
            </div>
          </form>

          {/* 账号与退出登录 */}
          {(authRequired || demo) && (
            <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-white/65 p-4.5">
              <div className="flex items-center gap-3">
                <div className="flex size-9 items-center justify-center rounded-full border border-celadon/20 bg-gradient-to-br from-celadon-soft to-apricot-soft text-xs font-medium text-ink">
                  {(userLabel || "我").slice(0, 1)}
                </div>
                <div>
                  <p className="text-xs font-semibold text-ink">{userLabel || "当前账号"}</p>
                  <p className="text-[11px] text-faint">{demo ? "当前处于离线演示模式" : "已在本机登录"}</p>
                </div>
              </div>
              <button
                type="button"
                disabled={loggingOut}
                onClick={async () => {
                  if (loggingOut) return;
                  setLoggingOut(true);
                  try {
                    await onLogout();
                  } finally {
                    setLoggingOut(false);
                  }
                }}
                className="pressable inline-flex items-center gap-1.5 rounded-full border border-lotus/30 bg-white px-4 py-1.5 text-xs font-medium text-lotus-deep hover:bg-lotus-soft disabled:opacity-50"
              >
                <LogOut className="size-3.5" />
                <span>{demo ? "退出演示" : loggingOut ? "退出中…" : "退出登录"}</span>
              </button>
            </section>
          )}
        </div>
      )}
    </ModalShell>
  );
}

/* ==================== 2. 翻聊天记录与回忆（不再切换会话） ==================== */

interface SearchModalProps {
  open: boolean;
  demo: boolean;
  kernelName: string;
  api: ApiClient;
  onClose: () => void;
  onNotify: (msg: string, tone?: "ok" | "err") => void;
}

export function SearchModal({ open, demo, kernelName, api, onClose, onNotify }: SearchModalProps) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [result, setResult] = useState<Awaited<ReturnType<ApiClient["search"]>> | null>(null);

  const displayName = kernelName || "她";

  async function runSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim() || demo || loading) return;
    setLoading(true);
    setExpandedKey(null);
    try {
      setResult(await api.search(query.trim()));
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "翻找失败", "err");
    } finally {
      setLoading(false);
    }
  }

  return (
    <ModalShell
      open={open}
      onClose={onClose}
      title="翻聊天记录与回忆"
      subtitle="搜一搜聊过的话、她记得的你，还有共同小本本。"
    >
      <form onSubmit={runSearch} className="flex gap-2">
        <input
          value={query}
          disabled={demo}
          onChange={e => setQuery(e.target.value)}
          placeholder={demo ? "演示模式暂不支持翻找" : "输入想找的关键词…"}
          autoFocus
          className="min-w-0 flex-1 rounded-xl border border-line bg-white/80 px-3.5 py-2 text-xs text-ink focus:border-celadon/60"
        />
        <button
          type="submit"
          disabled={demo || loading || !query.trim()}
          className="pressable inline-flex items-center gap-1.5 rounded-xl bg-celadon px-4 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
        >
          <Search className="size-3.5" />
          <span>{loading ? "翻找中…" : "找一找"}</span>
        </button>
      </form>

      {result && (
        <div className="mt-5 space-y-5 text-xs">
          {result.memories.length > 0 && (
            <div>
              <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-celadon-deep">
                <Sparkles className="size-3.5" />
                <span>她记得的你（{result.memories.length}）</span>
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
              <h4 className="mb-2 font-semibold text-wisteria-deep">共同小本本（{result.world.length}）</h4>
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
              <h4 className="mb-2 font-semibold text-apricot-deep">聊过的话（{result.messages.length}）</h4>
              <div className="space-y-1.5">
                {result.messages.map((m, i) => {
                  const key = `${m.session}-${m.seq}-${i}`;
                  const isExpanded = expandedKey === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setExpandedKey(curr => (curr === key ? null : key))}
                      className="pressable block w-full rounded-xl bg-white/75 px-3.5 py-2.5 text-left hover:bg-celadon-soft/45"
                    >
                      <div className="flex items-center justify-between gap-2 text-[10.5px] text-faint">
                        <span>{m.role === "user" ? "我" : displayName}</span>
                        {m.ts > 0 && <span>{formatChatTimestamp(m.ts)}</span>}
                      </div>
                      <p
                        className={`mt-1 whitespace-pre-wrap leading-6 text-ink ${
                          isExpanded ? "" : "line-clamp-2"
                        }`}
                      >
                        {m.content}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {result.memories.length === 0 && result.world.length === 0 && result.messages.length === 0 && (
            <p className="py-8 text-center text-faint">没有翻到和「{result.query}」相关的内容。</p>
          )}
        </div>
      )}
    </ModalShell>
  );
}

/* ==================== 3. 旧数据无损接管弹窗 ==================== */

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
      title="发现本机历史回忆"
      subtitle="检测到本机原有目录中有可接管的旧聊天记录与回忆。"
      maxWidth="max-w-md"
    >
      <p className="text-xs leading-6 text-muted">
        接管会只读迁移到当前账号里，原文件保持完整不被破坏。如果你希望从空白开始，可以直接跳过。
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

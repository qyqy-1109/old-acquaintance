import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Eye,
  KeyRound,
  Lock,
  Sparkles,
  Sun,
  TestTube2,
} from "lucide-react";
import type { ApiClient, HealthData } from "@/lib/api";

interface AuthEntryProps {
  api: ApiClient;
  health: HealthData;
  onAuthenticated: () => Promise<void>;
  onEnterDemo: () => void;
  onReplaySplash: () => void;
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

export function AuthEntry({
  api,
  health,
  onAuthenticated,
  onEnterDemo,
  onReplaySplash,
  onNotify,
}: AuthEntryProps) {
  const needsSetupKeys = !health.keys_ready;
  const needsAccountSetup = health.account_setup_required;

  const [step, setStep] = useState<"keys" | "account">(needsSetupKeys ? "keys" : "account");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(health.keys?.defaults?.WB_BASE_URL || "https://api.xiaomimimo.com/v1");
  const [model, setModel] = useState(health.keys?.defaults?.WB_MODEL || "mimo-v2.6-flash");
  const [embedKey, setEmbedKey] = useState("");
  const [embedBaseUrl, setEmbedBaseUrl] = useState(
    health.keys?.defaults?.WB_EMBED_BASE_URL || "https://maas.qianwenaiapi.com/compatible-mode/v1",
  );
  const [embedModel, setEmbedModel] = useState(health.keys?.defaults?.WB_EMBED_MODEL || "qwen3.7-text-embedding");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [savingKeys, setSavingKeys] = useState(false);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [inheritDefault, setInheritDefault] = useState(Boolean(health.legacy_data_available));
  const [loggingIn, setLoggingIn] = useState(false);

  function buildKeyValues(): Record<string, string> {
    const values: Record<string, string> = {};
    if (apiKey.trim()) values.WB_API_KEY = apiKey.trim();
    if (baseUrl.trim()) values.WB_BASE_URL = baseUrl.trim();
    if (model.trim()) values.WB_MODEL = model.trim();
    if (embedKey.trim()) values.WB_EMBED_API_KEY = embedKey.trim();
    if (embedBaseUrl.trim()) values.WB_EMBED_BASE_URL = embedBaseUrl.trim();
    if (embedModel.trim()) values.WB_EMBED_MODEL = embedModel.trim();
    return values;
  }

  async function handleTestKeys() {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testSettings(buildKeyValues());
      const entries = Object.entries(res);
      const allOk = entries.length > 0 && entries.every(([, v]) => v.ok);
      const parts = entries.map(([k, v]) => `${labelTestKey(k)}：${v.ok ? "连通" : v.message}`);
      setTestResult({ ok: allOk, text: parts.join(" · ") || "未检测到可测试配置" });
    } catch (err) {
      setTestResult({ ok: false, text: err instanceof Error ? err.message : "连接测试失败" });
    } finally {
      setTesting(false);
    }
  }

  async function handleSaveKeys(e: React.FormEvent) {
    e.preventDefault();
    setSavingKeys(true);
    try {
      const res = await api.saveSettings(buildKeyValues());
      if (res.keys?.ready) {
        onNotify("模型配置已保存", "ok");
        if (health.auth_required) {
          setStep("account");
        } else {
          await onAuthenticated();
        }
      } else {
        onNotify("请至少填写主对话 Key（或与 Embedding Key）", "err");
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "保存失败", "err");
    } finally {
      setSavingKeys(false);
    }
  }

  async function handleAccountSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password) return;
    setLoggingIn(true);
    try {
      await api.login(username.trim(), password, {
        setup: needsAccountSetup,
        inheritDefault: needsAccountSetup && inheritDefault,
      });
      onNotify(needsAccountSetup ? "账号已建好，欢迎来到旧识" : "欢迎回来", "ok");
      await onAuthenticated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "登录失败", "err");
    } finally {
      setLoggingIn(false);
    }
  }

  return (
    <div className="sunlit-canvas relative flex h-full w-full items-start justify-center overflow-y-auto px-4 py-12 sm:items-center">
      {/* 右上角：重放推窗见光开屏 */}
      <button
        type="button"
        onClick={onReplaySplash}
        aria-label="重放推窗见光开屏动画"
        className="pressable glass-pill fixed top-5 right-5 z-20 inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs text-muted hover:text-ink"
        title="重放「推窗见光」开屏动画"
      >
        <Sun className="size-3.5 text-apricot-deep" />
        <span>重放推窗</span>
      </button>

      <motion.div
        initial={{ opacity: 0, y: 14, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.42, ease: [0.23, 1, 0.32, 1] }}
        className="glass-pill relative z-10 my-auto w-full max-w-[460px] rounded-[32px] p-7 sm:p-9"
      >
        {/* 顶部标题 */}
        <div className="text-center">
          <div className="mx-auto mb-3 inline-flex items-center gap-1.5 rounded-full bg-celadon-soft/85 px-3 py-1 text-[11px] font-medium text-celadon-deep">
            <Sparkles className="size-3" />
            <span>旧识 V2 · 晴日青釉</span>
          </div>
          <h1 className="font-serif text-4xl tracking-[0.16em] text-ink" style={{ textIndent: "0.16em" }}>
            旧识
          </h1>
          <p className="mt-2 text-xs leading-5 text-muted">
            推窗见光，老友相逢。零演人剧本，只在需要时陪你好好说话。
          </p>
        </div>

        {/* 双步切换提示（首次配置模型 + 建号时展示） */}
        {needsSetupKeys && health.auth_required && (
          <div className="mt-6 flex items-center justify-center gap-2 text-[11px]">
            <button
              type="button"
              onClick={() => setStep("keys")}
              className={`pressable rounded-full px-3 py-1 ${
                step === "keys" ? "bg-celadon-soft font-medium text-celadon-deep" : "text-faint hover:text-ink"
              }`}
            >
              01 配置模型
            </button>
            <span className="text-faint">/</span>
            <button
              type="button"
              onClick={() => setStep("account")}
              className={`pressable rounded-full px-3 py-1 ${
                step === "account" ? "bg-celadon-soft font-medium text-celadon-deep" : "text-faint hover:text-ink"
              }`}
            >
              02 {needsAccountSetup ? "创建账号" : "密码登录"}
            </button>
          </div>
        )}

        <AnimatePresence mode="wait" initial={false}>
          {step === "keys" ? (
            <motion.form
              key="step-keys"
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 8 }}
              transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
              onSubmit={handleSaveKeys}
              className="mt-6 space-y-3.5"
            >
              <label className="block text-xs text-muted">
                主模型 API Key（OpenAI 兼容）
                <input
                  type="password"
                  value={apiKey}
                  onChange={e => setApiKey(e.target.value)}
                  placeholder="sk-..."
                  autoComplete="off"
                  className="mt-1.5 w-full rounded-2xl border border-line bg-white/80 px-4 py-2.5 text-sm text-ink focus:border-celadon/60"
                />
              </label>

              <div className="grid grid-cols-2 gap-2.5">
                <label className="block text-xs text-muted">
                  Base URL
                  <input
                    value={baseUrl}
                    onChange={e => setBaseUrl(e.target.value)}
                    className="mt-1.5 w-full rounded-2xl border border-line bg-white/80 px-3.5 py-2 text-xs text-ink focus:border-celadon/60"
                  />
                </label>
                <label className="block text-xs text-muted">
                  主对话模型
                  <input
                    value={model}
                    onChange={e => setModel(e.target.value)}
                    className="mt-1.5 w-full rounded-2xl border border-line bg-white/80 px-3.5 py-2 text-xs text-ink focus:border-celadon/60"
                  />
                </label>
              </div>

              <details className="rounded-2xl border border-line/80 bg-white/45 px-3.5 py-2.5 text-xs">
                <summary className="cursor-pointer select-none font-medium text-muted hover:text-ink">
                  单独配置 Embedding（留空则复用主 Key）
                </summary>
                <div className="mt-3 space-y-2.5">
                  <input
                    type="password"
                    value={embedKey}
                    onChange={e => setEmbedKey(e.target.value)}
                    placeholder="Embedding API Key（可选）"
                    className="w-full rounded-xl border border-line bg-white/85 px-3 py-2 text-xs text-ink"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={embedBaseUrl}
                      onChange={e => setEmbedBaseUrl(e.target.value)}
                      placeholder="Embed Base URL"
                      className="rounded-xl border border-line bg-white/85 px-3 py-2 text-xs text-ink"
                    />
                    <input
                      value={embedModel}
                      onChange={e => setEmbedModel(e.target.value)}
                      placeholder="Embed Model"
                      className="rounded-xl border border-line bg-white/85 px-3 py-2 text-xs text-ink"
                    />
                  </div>
                </div>
              </details>

              {testResult && (
                <p
                  className={`flex items-start gap-1.5 rounded-xl px-3 py-2 text-[11.5px] ${
                    testResult.ok
                      ? "bg-celadon-soft/75 text-celadon-deep"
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

              <div className="flex items-center gap-2.5 pt-1">
                <button
                  type="button"
                  disabled={testing}
                  onClick={handleTestKeys}
                  className="pressable inline-flex items-center justify-center gap-1.5 rounded-full border border-line bg-white/80 px-4 py-2.5 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-50"
                >
                  <TestTube2 className="size-3.5 text-celadon" />
                  <span>{testing ? "测试中…" : "测试连通"}</span>
                </button>
                <button
                  type="submit"
                  disabled={savingKeys}
                  className="pressable inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-[0_8px_20px_-6px_rgba(61,143,125,0.55)] hover:brightness-105 disabled:opacity-50"
                >
                  <KeyRound className="size-3.5" />
                  <span>{savingKeys ? "保存中…" : "保存并继续"}</span>
                  <ArrowRight className="size-3.5" />
                </button>
              </div>
            </motion.form>
          ) : (
            <motion.form
              key="step-account"
              initial={{ opacity: 0, x: 8 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -8 }}
              transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
              onSubmit={handleAccountSubmit}
              className="mt-6 space-y-4"
            >
              <label className="block text-xs text-muted">
                用户名
                <input
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  placeholder="输入你的称呼或用户名"
                  autoComplete="username"
                  required
                  className="mt-1.5 w-full rounded-2xl border border-line bg-white/80 px-4 py-2.5 text-sm text-ink focus:border-celadon/60"
                />
              </label>

              <label className="block text-xs text-muted">
                密码
                <input
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder={needsAccountSetup ? "设置 8 位以上本地密码" : "输入密码"}
                  autoComplete={needsAccountSetup ? "new-password" : "current-password"}
                  required
                  className="mt-1.5 w-full rounded-2xl border border-line bg-white/80 px-4 py-2.5 text-sm text-ink focus:border-celadon/60"
                />
              </label>

              {needsAccountSetup && health.legacy_data_available && (
                <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-apricot/25 bg-apricot-soft/75 px-3.5 py-2.5 text-xs text-ink">
                  <input
                    type="checkbox"
                    checked={inheritDefault}
                    onChange={e => setInheritDefault(e.target.checked)}
                    className="mt-0.5 accent-celadon"
                  />
                  <span>检测到本机旧数据，建号后无损接管历史记忆与世界书</span>
                </label>
              )}

              <button
                type="submit"
                disabled={loggingIn}
                className="pressable flex w-full items-center justify-center gap-2 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-3 text-sm font-medium text-white shadow-[0_10px_22px_-8px_rgba(61,143,125,0.6)] hover:brightness-105 disabled:opacity-50"
              >
                <Lock className="size-4" />
                <span>{loggingIn ? "进入中…" : needsAccountSetup ? "创建账号并进入" : "推门而入"}</span>
              </button>
            </motion.form>
          )}
        </AnimatePresence>

        {/* 底部体验入口 */}
        <div className="mt-6 flex items-center justify-between border-t border-line pt-4 text-xs">
          <span className="text-faint">还没准备 Key？</span>
          <button
            type="button"
            onClick={onEnterDemo}
            className="pressable inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 font-medium text-celadon-deep hover:bg-celadon-soft/80"
          >
            <Eye className="size-3.5" />
            <span>先看看界面（演示模式）</span>
          </button>
        </div>
      </motion.div>
    </div>
  );
}

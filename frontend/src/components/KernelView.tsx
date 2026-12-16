import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  CheckCircle2,
  ChevronDown,
  FileText,
  MapPin,
  Plus,
  Settings,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  Wand2,
} from "lucide-react";
import type {
  AppStateData,
  ClientLocation,
  KernelSnapshot,
  KernelUpdatePayload,
  VoiceSample,
} from "@/lib/api";
import { KERNEL_PRESETS, LIMITS } from "@/lib/labels";

interface KernelViewProps {
  stateData: AppStateData | null;
  avatarSrc: string;
  demo: boolean;
  ttsEnabled: boolean;
  clientLocation: ClientLocation | null;
  onSaveKernel: (payload: KernelUpdatePayload) => Promise<void>;
  onParseCard: (rawText: string) => Promise<{ draft: Partial<KernelSnapshot>; source: "json" | "llm" }>;
  onUploadAvatar: (file: File) => Promise<void>;
  onToggleTts: () => void;
  onRequestLocation: () => void;
  onOpenSettings: () => void;
}

export function KernelView({
  stateData,
  avatarSrc,
  demo,
  ttsEnabled,
  clientLocation,
  onSaveKernel,
  onParseCard,
  onUploadAvatar,
  onToggleTts,
  onRequestLocation,
  onOpenSettings,
}: KernelViewProps) {
  const kernel = stateData?.kernel;
  const kernelSyncKey = kernel
    ? JSON.stringify([
        kernel.updated_at,
        kernel.name,
        kernel.call_user,
        kernel.user_call_me,
        kernel.core,
        kernel.relationship,
        kernel.greeting,
        kernel.principles,
        kernel.voice_samples,
      ])
    : "";

  const [name, setName] = useState(kernel?.name || "旧识");
  const [callUser, setCallUser] = useState(kernel?.call_user || "");
  const [userCallMe, setUserCallMe] = useState(kernel?.user_call_me || "");
  const [core, setCore] = useState(kernel?.core || "");
  const [relationship, setRelationship] = useState(kernel?.relationship || "");
  const [greeting, setGreeting] = useState(kernel?.greeting || "");
  const [voiceSamples, setVoiceSamples] = useState<VoiceSample[]>(kernel?.voice_samples || []);
  const [principles, setPrinciples] = useState((kernel?.principles || []).join("\n"));

  const [saving, setSaving] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);

  // 决策 3：折叠「粘贴文本 / JSON 一键整理」
  const [importOpen, setImportOpen] = useState(false);
  const [rawCardText, setRawCardText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [parseNotice, setParseNotice] = useState<string | null>(null);
  const [appliedPresetId, setAppliedPresetId] = useState<string | null>(null);

  const avatarInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!kernel) return;
    setName(kernel.name || "旧识");
    setCallUser(kernel.call_user || "");
    setUserCallMe(kernel.user_call_me || "");
    setCore(kernel.core || "");
    setRelationship(kernel.relationship || "");
    setGreeting(kernel.greeting || "");
    setVoiceSamples(Array.isArray(kernel.voice_samples) ? kernel.voice_samples : []);
    setPrinciples((kernel.principles || []).join("\n"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kernelSyncKey]);

  const tools = stateData?.tools;
  const principleList = principles
    .split("\n")
    .map(s => s.trim())
    .filter(Boolean);
  const principleCount = principleList.length;

  function applyPreset(preset: (typeof KERNEL_PRESETS)[number]) {
    setName(preset.name);
    setCallUser(preset.call_user);
    setUserCallMe(preset.user_call_me);
    setCore(preset.core);
    setRelationship(preset.relationship);
    setGreeting(preset.greeting);
    setVoiceSamples(preset.voice_samples.map(s => ({ ...s })));
    setPrinciples(preset.principles.join("\n"));
    setAppliedPresetId(preset.id);
    setParseNotice(`已把「${preset.name}」的设定填进下方表单，预览微调后点「保存」就会生效。`);
  }

  async function handleParseCard() {
    if (!rawCardText.trim() || parsing || demo) return;
    setParsing(true);
    setParseNotice(null);
    try {
      const res = await onParseCard(rawCardText.trim());
      const draft = res.draft || {};
      if (typeof draft.name === "string" && draft.name.trim()) setName(draft.name.trim());
      if (typeof draft.call_user === "string") setCallUser(draft.call_user.trim());
      if (typeof draft.user_call_me === "string") setUserCallMe(draft.user_call_me.trim());
      if (typeof draft.core === "string" && draft.core.trim()) setCore(draft.core.trim());
      if (typeof draft.relationship === "string") setRelationship(draft.relationship.trim());
      if (typeof draft.greeting === "string") setGreeting(draft.greeting.trim());
      if (Array.isArray(draft.principles) && draft.principles.length > 0) {
        setPrinciples(draft.principles.slice(0, LIMITS.kernelPrinciples).join("\n"));
      }
      if (Array.isArray(draft.voice_samples) && draft.voice_samples.length > 0) {
        setVoiceSamples(
          draft.voice_samples
            .slice(0, LIMITS.voiceSamplesMax)
            .map(s => ({ user: String(s.user || ""), assistant: String(s.assistant || "") })),
        );
      }
      setAppliedPresetId(null);
      setParseNotice(
        res.source === "json"
          ? "已从 JSON 角色卡整理进下方表单，核对微调后点「保存」生效。"
          : "已帮你把人设文本整理进下方表单，核对微调后点「保存」生效。",
      );
      setImportOpen(false);
    } catch {
      // 错误提示由上层统一 toast 处理
    } finally {
      setParsing(false);
    }
  }

  function updateVoiceSample(idx: number, field: "user" | "assistant", value: string) {
    setVoiceSamples(prev =>
      prev.map((item, i) => (i === idx ? { ...item, [field]: value } : item)),
    );
  }

  function addVoiceSample() {
    if (voiceSamples.length >= LIMITS.voiceSamplesMax) return;
    setVoiceSamples(prev => [...prev, { user: "", assistant: "" }]);
  }

  function removeVoiceSample(idx: number) {
    setVoiceSamples(prev => prev.filter((_, i) => i !== idx));
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, ease: [0.23, 1, 0.32, 1] }}
      className="touch-scroll h-full overflow-y-auto px-4 pt-[calc(4.75rem+env(safe-area-inset-top))] pb-[calc(6.25rem+env(safe-area-inset-bottom))] sm:px-8 md:pt-20 md:pb-12 md:pl-28"
    >
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <h2 className="font-serif text-3xl text-ink">{name.trim() || "她"}</h2>
          <p className="mt-1.5 text-xs text-muted">
            调调她的称呼、性格、关系和说话语气，让她更像住在你聊天框里的那个人。
          </p>
        </div>

        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
          {/* 主栏：她的专属档案 */}
          <form
            onSubmit={async e => {
              e.preventDefault();
              if (saving) return;
              setSaving(true);
              try {
                const cleanSamples = voiceSamples
                  .map(s => ({ user: s.user.trim(), assistant: s.assistant.trim() }))
                  .filter(s => s.user || s.assistant)
                  .slice(0, LIMITS.voiceSamplesMax);

                await onSaveKernel({
                  name: name.trim() || "旧识",
                  call_user: callUser.trim(),
                  user_call_me: userCallMe.trim(),
                  core: core.trim(),
                  relationship: relationship.trim(),
                  greeting: greeting.trim(),
                  voice_samples: cleanSamples,
                  principles: principleList.slice(0, LIMITS.kernelPrinciples),
                });
                setParseNotice(null);
              } finally {
                setSaving(false);
              }
            }}
            className="glass-pill space-y-5 rounded-3xl p-4.5 sm:p-6"
          >
            {/* 头像 + 名字 */}
            <div className="flex flex-wrap items-center gap-4">
              <div className="relative size-[68px] shrink-0 overflow-hidden rounded-full border-2 border-white bg-gradient-to-br from-celadon-soft via-[#fffdf9] to-apricot-soft shadow-sm">
                {avatarSrc ? (
                  <img src={avatarSrc} alt={name || "她的头像"} className="h-full w-full object-cover" />
                ) : (
                  <div className="flex h-full w-full items-center justify-center font-serif text-2xl text-celadon-deep">
                    {(name || "她").slice(0, 1)}
                  </div>
                )}
              </div>

              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex flex-wrap items-center gap-2.5">
                  <input
                    value={name}
                    onChange={e => setName(e.target.value)}
                    maxLength={LIMITS.kernelName}
                    required
                    aria-label="她的名字"
                    placeholder="她的名字"
                    className="min-w-0 flex-1 rounded-xl border border-line bg-white/80 px-3.5 py-2 font-serif text-base text-ink focus:border-celadon/60 sm:w-44 sm:flex-none"
                  />
                  <input
                    ref={avatarInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={async e => {
                      const f = e.target.files?.[0];
                      e.target.value = "";
                      if (!f || uploadingAvatar) return;
                      setUploadingAvatar(true);
                      try {
                        await onUploadAvatar(f);
                      } finally {
                        setUploadingAvatar(false);
                      }
                    }}
                  />
                  <button
                    type="button"
                    disabled={uploadingAvatar || demo}
                    onClick={() => avatarInputRef.current?.click()}
                    className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white/80 px-3.5 py-1.5 text-xs text-ink hover:border-celadon/40 disabled:opacity-50"
                  >
                    <Upload className="size-3.5 text-celadon" />
                    <span>{uploadingAvatar ? "上传中…" : "换张头像"}</span>
                  </button>
                </div>
                <p className="text-[11px] text-faint">支持 PNG / JPG / WebP，头像只存在你本机</p>
              </div>
            </div>

            {/* 4 套 AI 女友预设 */}
            <div className="space-y-2.5 border-t border-line pt-4">
              <div className="flex items-center gap-1.5 text-xs text-muted">
                <Wand2 className="size-3.5 text-apricot-deep" />
                <span>挑一个心动的起点（点选填入，可自由微调再保存）</span>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {KERNEL_PRESETS.map(preset => {
                  const matched =
                    appliedPresetId === preset.id ||
                    (name.trim() === preset.name && core.trim() === preset.core.trim());
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => applyPreset(preset)}
                      className={`pressable rounded-2xl border px-3.5 py-2.5 text-left transition-colors ${
                        matched
                          ? "border-celadon/45 bg-celadon-soft/75"
                          : "border-line bg-white/65 hover:border-celadon/35 hover:bg-white/90"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`font-serif text-sm font-medium ${matched ? "text-celadon-deep" : "text-ink"}`}>
                          {preset.label}
                        </span>
                        <span className="rounded-full bg-paper-warm/90 px-2 py-0.5 text-[10px] text-muted">
                          {preset.tag}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-faint">{preset.hint}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 决策 3：折叠面板「粘贴文本 / JSON 一键整理」 */}
            <div className="rounded-2xl border border-line/90 bg-white/55">
              <button
                type="button"
                aria-expanded={importOpen}
                onClick={() => setImportOpen(v => !v)}
                className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-xs font-medium text-ink hover:text-celadon-deep"
              >
                <span className="inline-flex items-center gap-2">
                  <FileText className="size-3.5 text-wisteria-deep" />
                  <span>粘贴人设文本 / JSON 一键整理</span>
                </span>
                <ChevronDown
                  className={`size-3.5 text-faint transition-transform duration-200 ${
                    importOpen ? "rotate-180" : ""
                  }`}
                />
              </button>

              <AnimatePresence initial={false}>
                {importOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
                    className="overflow-hidden"
                  >
                    <div className="space-y-3 border-t border-line/80 px-4 py-3.5">
                      <p className="text-[11px] leading-5 text-muted">
                        把你写好的人物小传、聊天风格说明或 JSON 角色卡直接贴进来，点「帮我整理」自动填进下面的表单，你可以先看一遍再决定保存。
                      </p>
                      <textarea
                        rows={4}
                        value={rawCardText}
                        disabled={parsing || demo}
                        onChange={e => setRawCardText(e.target.value)}
                        placeholder='直接粘贴一段文字或 JSON，例如：{"name": "林溪", "call_user": "阿念", "core": "..."}'
                        className="w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-wisteria/60 disabled:opacity-60"
                      />
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          disabled={parsing || demo || !rawCardText.trim()}
                          onClick={() => void handleParseCard()}
                          className="pressable inline-flex items-center gap-1.5 rounded-full bg-island px-4 py-1.5 text-xs font-medium text-white hover:bg-island/88 disabled:opacity-45"
                        >
                          <Sparkles className="size-3.5 text-apricot" />
                          <span>{parsing ? "整理中…" : "帮我整理"}</span>
                        </button>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {parseNotice && (
              <div className="flex items-start gap-2 rounded-2xl bg-celadon-soft/75 px-3.5 py-2.5 text-xs text-celadon-deep">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" />
                <span>{parseNotice}</span>
              </div>
            )}

            {/* 称呼两列并排 */}
            <div className="grid gap-3.5 sm:grid-cols-2">
              <label className="block text-xs text-muted">
                她怎么叫你
                <input
                  value={callUser}
                  onChange={e => setCallUser(e.target.value)}
                  maxLength={LIMITS.callUser}
                  placeholder="比如：阿辞、宝宝、笨蛋"
                  className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-celadon/60"
                />
              </label>
              <label className="block text-xs text-muted">
                你怎么叫她
                <input
                  value={userCallMe}
                  onChange={e => setUserCallMe(e.target.value)}
                  maxLength={LIMITS.userCallMe}
                  placeholder="比如：念念、知微、姐姐"
                  className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-celadon/60"
                />
              </label>
            </div>

            {/* 她的样子 */}
            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>她的样子（性格与底色）</span>
                <span
                  className={`tabular-nums text-[11px] ${
                    core.length >= LIMITS.kernelCore - 60 ? "text-apricot-deep" : "text-faint"
                  }`}
                >
                  {core.length} / {LIMITS.kernelCore}
                </span>
              </span>
              <textarea
                rows={4}
                value={core}
                onChange={e => setCore(e.target.value)}
                maxLength={LIMITS.kernelCore}
                placeholder="写写她的脾气、说话节奏、可爱的小习惯，或者她平时最让你心动的样子…"
                className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            {/* 你们的关系与相处感 */}
            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>你们的关系与相处感</span>
                <span className="tabular-nums text-[11px] text-faint">
                  {relationship.length} / {LIMITS.kernelRelationship}
                </span>
              </span>
              <textarea
                rows={2}
                value={relationship}
                onChange={e => setRelationship(e.target.value)}
                maxLength={LIMITS.kernelRelationship}
                placeholder="比如：在一起两年的同居恋人、嘴硬护短的青梅、细水长流的晚安伴侣…"
                className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            {/* 开场白 */}
            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>开场白</span>
                <span className="tabular-nums text-[11px] text-faint">
                  {greeting.length} / {LIMITS.kernelGreeting}
                </span>
              </span>
              <textarea
                rows={2}
                value={greeting}
                onChange={e => setGreeting(e.target.value)}
                maxLength={LIMITS.kernelGreeting}
                placeholder="聊天空着的时候，她会先对你说的一句暖心问候…"
                className="mt-1.5 w-full resize-none rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            {/* 说话示范（0~4 组短对话） */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-muted">
                  说话示范（{voiceSamples.length} / {LIMITS.voiceSamplesMax} 组短对话，帮她拿捏语气）
                </span>
                {voiceSamples.length < LIMITS.voiceSamplesMax && (
                  <button
                    type="button"
                    onClick={addVoiceSample}
                    className="pressable inline-flex items-center gap-1 rounded-full bg-celadon-soft/80 px-3 py-1 text-[11px] font-medium text-celadon-deep hover:bg-celadon-soft"
                  >
                    <Plus className="size-3" />
                    <span>加一组示范</span>
                  </button>
                )}
              </div>

              {voiceSamples.length === 0 ? (
                <p className="rounded-2xl border border-dashed border-line px-4 py-3 text-[11px] text-faint">
                  还没有示范对话；加一两组你们平时的日常对话，她的语气会更贴近你心里想的样子。
                </p>
              ) : (
                <div className="space-y-2.5">
                  {voiceSamples.map((sample, idx) => (
                    <div
                      key={idx}
                      className="space-y-2 rounded-2xl border border-line/85 bg-white/60 p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-medium text-muted">示范 {idx + 1}</span>
                        <button
                          type="button"
                          onClick={() => removeVoiceSample(idx)}
                          aria-label={`删除示范 ${idx + 1}`}
                          className="pressable rounded-lg p-1 text-faint hover:bg-lotus-soft hover:text-lotus-deep"
                        >
                          <Trash2 className="size-3" />
                        </button>
                      </div>
                      <input
                        value={sample.user}
                        onChange={e => updateVoiceSample(idx, "user", e.target.value)}
                        maxLength={LIMITS.voiceSampleLine}
                        placeholder="你说：比如「今天加班好累啊」"
                        className="w-full rounded-xl border border-line bg-white/85 px-3 py-2 text-xs text-ink focus:border-celadon/60"
                      />
                      <textarea
                        rows={2}
                        value={sample.assistant}
                        onChange={e => updateVoiceSample(idx, "assistant", e.target.value)}
                        maxLength={LIMITS.voiceSampleLine * 2}
                        placeholder="她回：比如「怎么又弄这么晚，快坐下歇会儿，今晚我听你吐槽。」"
                        className="w-full resize-none rounded-xl border border-line bg-white/85 px-3 py-2 text-xs leading-5 text-ink focus:border-celadon/60"
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 相处小习惯（最多 5 条） */}
            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>相处小习惯（每行一条，最多 {LIMITS.kernelPrinciples} 条）</span>
                <span
                  className={`tabular-nums text-[11px] ${
                    principleCount > LIMITS.kernelPrinciples ? "font-medium text-lotus-deep" : "text-faint"
                  }`}
                >
                  {principleCount} / {LIMITS.kernelPrinciples}
                </span>
              </span>
              <textarea
                rows={4}
                value={principles}
                onChange={e => setPrinciples(e.target.value)}
                placeholder="每行写一条你们相处的默契小习惯…"
                className="mt-1.5 w-full resize-none rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            <div className="pt-1">
              <button
                type="submit"
                disabled={saving || demo}
                className="pressable inline-flex items-center gap-2 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-6 py-2.5 text-xs font-medium text-white shadow-[0_8px_20px_-6px_rgba(61,143,125,0.55)] hover:brightness-105 disabled:opacity-50"
              >
                <span>{saving ? "保存中…" : "保存她的档案"}</span>
              </button>
            </div>
          </form>

          {/* 副栏：轻盈相处开关 + 克制高级设置入口 */}
          <div className="space-y-4">
            <section className="glass-pill rounded-3xl p-5">
              <h3 className="text-sm font-semibold text-ink">相处开关</h3>
              <p className="mt-1 text-xs text-muted">一些随时可以打开或关掉的小习惯。</p>

              <div className="mt-4 divide-y divide-line">
                {/* 她的声音 */}
                <div className="flex items-center justify-between gap-3 py-3.5">
                  <div className="min-w-0">
                    <p className="flex items-center gap-1.5 text-xs font-medium text-ink">
                      <Volume2 className="size-3.5 text-celadon" />
                      <span>她的声音</span>
                    </p>
                    <p className="mt-0.5 text-[11px] text-faint">
                      {ttsEnabled
                        ? "回复时会轻声读给你听"
                        : tools?.tts_ready
                        ? "已静音，随时可以开启"
                        : "静音中（可在设置里配好语音）"}
                    </p>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={ttsEnabled}
                    aria-label="切换她的声音"
                    onClick={onToggleTts}
                    className={`pressable relative inline-flex h-6 w-11 shrink-0 items-center rounded-full p-0.5 transition-colors ${
                      ttsEnabled ? "bg-celadon" : "bg-ink/15"
                    }`}
                  >
                    <span
                      className={`size-5 rounded-full bg-white shadow-xs transition-transform duration-200 ${
                        ttsEnabled ? "translate-x-5" : "translate-x-0"
                      }`}
                    />
                  </button>
                </div>

                {/* 告诉她你在哪 */}
                <div className="flex items-center justify-between gap-3 py-3.5">
                  <div className="min-w-0">
                    <p className="flex items-center gap-1.5 text-xs font-medium text-ink">
                      <MapPin className="size-3.5 text-apricot-deep" />
                      <span>告诉她你在哪</span>
                    </p>
                    <p className="mt-0.5 text-[11px] text-faint">
                      {clientLocation
                        ? "她已知道你大概在哪个城市"
                        : tools?.amap_city
                        ? `未定位，默认按 ${tools.amap_city} 看天气`
                        : "还没告诉她，聊天气或周边时可点一下"}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={demo}
                    onClick={onRequestLocation}
                    className="pressable shrink-0 rounded-full border border-line bg-white/80 px-3 py-1.5 text-[11px] font-medium text-ink hover:border-celadon/40 hover:text-celadon-deep disabled:opacity-45"
                  >
                    {clientLocation ? "更新" : "定位"}
                  </button>
                </div>
              </div>
            </section>

            {/* 底部克制柔和的次级设置入口 */}
            <button
              type="button"
              onClick={onOpenSettings}
              className="pressable glass-pill flex w-full items-center justify-between rounded-2xl px-4.5 py-3.5 text-left text-xs text-muted hover:border-celadon/35 hover:text-ink"
            >
              <span className="inline-flex items-center gap-2">
                <Settings className="size-3.5 text-faint" />
                <span>连接、数据与高级设置</span>
              </span>
              <span className="text-[11px] text-faint">展开</span>
            </button>
          </div>
        </div>
      </div>
    </motion.div>
  );
}

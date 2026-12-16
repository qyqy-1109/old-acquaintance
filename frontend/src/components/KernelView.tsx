import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowRight,
  BookHeart,
  CheckCircle2,
  ChevronDown,
  FileText,
  MapPin,
  Plus,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
} from "lucide-react";
import type {
  AppStateData,
  ClientLocation,
  KernelDraft,
  KernelParseMode,
  KernelUpdatePayload,
  VoiceSample,
  WorldEntry,
} from "@/lib/api";
import { KERNEL_EXPAND_HINTS, LIMITS } from "@/lib/labels";

interface KernelViewProps {
  stateData: AppStateData | null;
  avatarSrc: string;
  demo: boolean;
  ttsEnabled: boolean;
  clientLocation: ClientLocation | null;
  worldEntries?: WorldEntry[];
  onOpenWorld?: () => void;
  onSeedWorld?: () => Promise<void>;
  onSaveKernel: (payload: KernelUpdatePayload) => Promise<void>;
  onParseCard: (
    rawText: string,
    mode?: KernelParseMode,
  ) => Promise<{ draft: KernelDraft; source: "json" | "llm" }>;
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
  worldEntries = [],
  onOpenWorld,
  onSeedWorld,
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
        kernel.life_notes || "",
        kernel.speech_style || "",
        kernel.emotional_pattern || "",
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
  const [lifeNotes, setLifeNotes] = useState(kernel?.life_notes || "");
  const [speechStyle, setSpeechStyle] = useState(kernel?.speech_style || "");
  const [emotionalPattern, setEmotionalPattern] = useState(kernel?.emotional_pattern || "");
  const [greeting, setGreeting] = useState(kernel?.greeting || "");
  const [voiceSamples, setVoiceSamples] = useState<VoiceSample[]>(kernel?.voice_samples || []);
  const [principles, setPrinciples] = useState((kernel?.principles || []).join("\n"));

  const [saving, setSaving] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [seedingWorld, setSeedingWorld] = useState(false);
  const [dirty, setDirty] = useState(false);

  // 第二层：默认收起的微调 / 角色卡导入手风琴
  const [creatorOpen, setCreatorOpen] = useState(false);
  const [creatorTab, setCreatorTab] = useState<KernelParseMode>("expand");
  const [expandPrompt, setExpandPrompt] = useState("");
  const [rawCardText, setRawCardText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // 第三层：默认折叠的「细节工坊」手风琴
  const [detailsOpen, setDetailsOpen] = useState(false);

  const avatarInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!kernel) return;
    setName(kernel.name || "旧识");
    setCallUser(kernel.call_user || "");
    setUserCallMe(kernel.user_call_me || "");
    setCore(kernel.core || "");
    setRelationship(kernel.relationship || "");
    setLifeNotes(kernel.life_notes || "");
    setSpeechStyle(kernel.speech_style || "");
    setEmotionalPattern(kernel.emotional_pattern || "");
    setGreeting(kernel.greeting || "");
    setVoiceSamples(Array.isArray(kernel.voice_samples) ? kernel.voice_samples : []);
    setPrinciples((kernel.principles || []).join("\n"));
    setDirty(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kernelSyncKey]);

  const tools = stateData?.tools;
  const principleList = principles
    .split("\n")
    .map(s => s.trim())
    .filter(Boolean);
  const principleCount = principleList.length;

  function buildPayload(): KernelUpdatePayload {
    const cleanSamples = voiceSamples
      .map(s => ({ user: s.user.trim(), assistant: s.assistant.trim() }))
      .filter(s => s.user || s.assistant)
      .slice(0, LIMITS.voiceSamplesMax);

    return {
      name: name.trim() || "旧识",
      call_user: callUser.trim(),
      user_call_me: userCallMe.trim(),
      core: core.trim(),
      relationship: relationship.trim(),
      life_notes: lifeNotes.trim(),
      speech_style: speechStyle.trim(),
      emotional_pattern: emotionalPattern.trim(),
      greeting: greeting.trim(),
      voice_samples: cleanSamples,
      principles: principleList.slice(0, LIMITS.kernelPrinciples),
    };
  }

  async function saveCurrentKernel() {
    if (saving || demo) return;
    setSaving(true);
    try {
      await onSaveKernel(buildPayload());
      setDirty(false);
      setNotice(null);
    } finally {
      setSaving(false);
    }
  }

  async function handleSeedWorldClick() {
    if (seedingWorld || !onSeedWorld) return;
    setSeedingWorld(true);
    try {
      await onSeedWorld();
    } finally {
      setSeedingWorld(false);
    }
  }

  function applyDraftFields(draft: KernelDraft) {
    if (typeof draft.name === "string" && draft.name.trim()) setName(draft.name.trim());
    if (typeof draft.call_user === "string") setCallUser(draft.call_user.trim());
    if (typeof draft.user_call_me === "string") setUserCallMe(draft.user_call_me.trim());
    if (typeof draft.core === "string" && draft.core.trim()) setCore(draft.core.trim());
    if (typeof draft.relationship === "string") setRelationship(draft.relationship.trim());
    if (typeof draft.life_notes === "string") setLifeNotes(draft.life_notes.trim());
    if (typeof draft.speech_style === "string") setSpeechStyle(draft.speech_style.trim());
    if (typeof draft.emotional_pattern === "string") setEmotionalPattern(draft.emotional_pattern.trim());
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
  }

  async function handleRunCreator(mode: KernelParseMode) {
    const sourceText = (mode === "expand" ? expandPrompt : rawCardText).trim();
    if (!sourceText || parsing || demo) return;
    setParsing(true);
    setNotice(null);
    try {
      const res = await onParseCard(sourceText, mode);
      applyDraftFields(res.draft || {});
      setDirty(true);
      setDetailsOpen(true);
      setNotice(
        mode === "expand"
          ? "已根据你的描述细化好完整人设并展开细节工坊，确认满意后点「保存」生效。"
          : res.source === "json"
          ? "已从 JSON 角色卡整理进细节工坊，核对微调后点「保存」生效。"
          : "已帮你把人设文本整理进细节工坊，核对微调后点「保存」生效。",
      );
    } catch {
      // 错误提示由上层统一 toast 处理
    } finally {
      setParsing(false);
    }
  }

  function updateVoiceSample(idx: number, field: "user" | "assistant", value: string) {
    setDirty(true);
    setVoiceSamples(prev =>
      prev.map((item, i) => (i === idx ? { ...item, [field]: value } : item)),
    );
  }

  function addVoiceSample() {
    if (voiceSamples.length >= LIMITS.voiceSamplesMax) return;
    setDirty(true);
    setVoiceSamples(prev => [...prev, { user: "", assistant: "" }]);
  }

  function removeVoiceSample(idx: number) {
    setDirty(true);
    setVoiceSamples(prev => prev.filter((_, i) => i !== idx));
  }

  const filledRichCount = [lifeNotes, speechStyle, emotionalPattern].filter(s => s.trim()).length;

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
            她的称呼、生活世界与性格细节都安安静静收在这里，平时不必操心，想微调随时来改。
          </p>
        </div>

        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
          {/* 主栏：三层渐进披露档案 */}
          <form
            onSubmit={async e => {
              e.preventDefault();
              await saveCurrentKernel();
            }}
            className="space-y-5"
          >
            {/* ==================== 第一层：首屏 · 单主角专属档案 + 她的生活世界入口 ==================== */}
            <section className="glass-pill space-y-5 rounded-3xl p-4.5 sm:p-6">
              {/* 紧凑身份区：头像 + 名字 + 互相称呼 */}
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-4">
                  <div className="relative size-[64px] shrink-0 overflow-hidden rounded-full border-2 border-white bg-gradient-to-br from-celadon-soft via-[#fffdf9] to-apricot-soft shadow-sm">
                    {avatarSrc ? (
                      <img src={avatarSrc} alt={name || "她的头像"} className="h-full w-full object-cover" />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center font-serif text-2xl text-celadon-deep">
                        {(name || "她").slice(0, 1)}
                      </div>
                    )}
                  </div>

                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <input
                        value={name}
                        onChange={e => {
                          setName(e.target.value);
                          setDirty(true);
                        }}
                        maxLength={LIMITS.kernelName}
                        required
                        aria-label="她的名字"
                        placeholder="她的名字"
                        className="min-w-0 flex-1 rounded-xl border border-line bg-white/80 px-3.5 py-2 font-serif text-[16px] text-ink focus:border-celadon/60 sm:w-44 sm:flex-none md:text-base"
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
                    <p className="text-[11px] text-faint">支持 PNG / JPG / WebP，头像仅保存在本机</p>
                  </div>
                </div>

                {/* 互相称呼两列并排 */}
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block text-xs text-muted">
                    她怎么叫你
                    <input
                      value={callUser}
                      onChange={e => {
                        setCallUser(e.target.value);
                        setDirty(true);
                      }}
                      maxLength={LIMITS.callUser}
                      placeholder="留空默认直接叫你「你」"
                      className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2 text-[16px] text-ink focus:border-celadon/60 md:text-sm"
                    />
                  </label>
                  <label className="block text-xs text-muted">
                    你怎么叫她
                    <input
                      value={userCallMe}
                      onChange={e => {
                        setUserCallMe(e.target.value);
                        setDirty(true);
                      }}
                      maxLength={LIMITS.userCallMe}
                      placeholder="比如：知微"
                      className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2 text-[16px] text-ink focus:border-celadon/60 md:text-sm"
                    />
                  </label>
                </div>
              </div>

              {/* 她的生活世界入口卡 */}
              <div className="space-y-3 border-t border-line pt-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-ink">
                    <BookHeart className="size-3.5 text-celadon" />
                    <span>她的生活世界</span>
                  </div>
                  <span className="text-[11px] text-faint">
                    {worldEntries.length > 0
                      ? `已收录 ${worldEntries.length} 处生活切片 · 平时零打扰，聊到自然想起`
                      : "暂未收录生活切片 · 平时零打扰，聊到自然想起"}
                  </span>
                </div>

                {worldEntries.length > 0 ? (
                  <div className="flex flex-col gap-3 rounded-2xl border border-line/80 bg-white/65 p-3.5 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {worldEntries.slice(0, 6).map(entry => (
                        <span
                          key={entry.id}
                          className="rounded-full bg-celadon-soft/80 px-2.5 py-1 text-[11px] text-celadon-deep"
                        >
                          {entry.subject}
                        </span>
                      ))}
                      {worldEntries.length > 6 && (
                        <span className="rounded-full bg-paper-warm/95 px-2.5 py-1 text-[11px] tabular-nums text-muted">
                          +{worldEntries.length - 6}
                        </span>
                      )}
                    </div>
                    {onOpenWorld && (
                      <button
                        type="button"
                        onClick={onOpenWorld}
                        className="pressable inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full border border-celadon/30 bg-white/90 px-3.5 py-1.5 text-[11.5px] font-medium text-celadon-deep transition-colors hover:border-celadon/55 hover:bg-celadon-soft/50"
                      >
                        <span>去共同小本本查看 / 编辑</span>
                        <ArrowRight className="size-3" />
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="flex flex-col gap-3 rounded-2xl border border-dashed border-line bg-white/55 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <p className="text-[11.5px] leading-5 text-muted">
                      把她的画室、三花猫芝麻、编辑老陈与常去的小店收进共同小本本，聊天聊到时她会自然接上。
                    </p>
                    {onSeedWorld && (
                      <button
                        type="button"
                        disabled={seedingWorld}
                        onClick={() => void handleSeedWorldClick()}
                        className="pressable inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-celadon-soft/90 px-4 py-2 text-[11.5px] font-medium text-celadon-deep transition-colors hover:bg-celadon-soft disabled:opacity-50"
                      >
                        <Sparkles className="size-3.5" />
                        <span>{seedingWorld ? "正在载入…" : "载入沈知微的生活世界（12 条）"}</span>
                      </button>
                    )}
                  </div>
                )}
              </div>
            </section>

            {/* ==================== 第二层：默认收起的共创 / 角色卡导入手风琴 ==================== */}
            <section className="glass-pill overflow-hidden rounded-3xl">
              <button
                type="button"
                aria-expanded={creatorOpen}
                onClick={() => setCreatorOpen(v => !v)}
                className="flex w-full items-center justify-between gap-3 px-4.5 py-4 text-left transition-colors hover:bg-white/40 sm:px-6"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Sparkles className="size-4 text-apricot-deep" />
                    <span className="text-sm font-medium text-ink">
                      想微调她的性格，或导入其他角色卡？
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-faint">
                    说几句话微调 / 改写她的设定，或粘贴现成的人物小传 / JSON 角色卡
                  </p>
                </div>
                <ChevronDown
                  className={`size-4 shrink-0 text-muted transition-transform duration-200 ${
                    creatorOpen ? "rotate-180" : ""
                  }`}
                />
              </button>

              <AnimatePresence initial={false}>
                {creatorOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.24, ease: [0.23, 1, 0.32, 1] }}
                    className="overflow-hidden"
                  >
                    <div className="space-y-3.5 border-t border-line px-4.5 py-4.5 sm:px-6 sm:py-5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div
                          role="tablist"
                          aria-label="人设微调与导入方式"
                          className="inline-flex rounded-full border border-line bg-paper-warm/70 p-0.5"
                        >
                          <button
                            type="button"
                            role="tab"
                            aria-selected={creatorTab === "expand"}
                            onClick={() => setCreatorTab("expand")}
                            className={`pressable inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                              creatorTab === "expand"
                                ? "bg-white text-celadon-deep shadow-xs"
                                : "text-muted hover:text-ink"
                            }`}
                          >
                            <Sparkles className="size-3.5 text-apricot-deep" />
                            <span>说几句话微调 / 改写她</span>
                          </button>
                          <button
                            type="button"
                            role="tab"
                            aria-selected={creatorTab === "parse"}
                            onClick={() => setCreatorTab("parse")}
                            className={`pressable inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
                              creatorTab === "parse"
                                ? "bg-white text-celadon-deep shadow-xs"
                                : "text-muted hover:text-ink"
                            }`}
                          >
                            <FileText className="size-3.5 text-wisteria-deep" />
                            <span>粘贴设定 / 角色卡 JSON</span>
                          </button>
                        </div>
                      </div>

                      {creatorTab === "expand" ? (
                        <div className="space-y-3">
                          <p className="text-[11px] leading-5 text-muted">
                            用一两句话说出想怎么微调她（或换个你心里的人设），自动整理日常作息、说话口癖、禁用词与示范对话。
                          </p>
                          <textarea
                            rows={2}
                            value={expandPrompt}
                            disabled={parsing || demo}
                            onChange={e => setExpandPrompt(e.target.value)}
                            placeholder="比如：让沈知微多一点毒舌吐槽，少一点慢热，熟悉之后会顺手接梗…"
                            className="w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 disabled:opacity-60 md:text-sm"
                          />

                          <div className="flex flex-wrap gap-1.5">
                            {KERNEL_EXPAND_HINTS.slice(0, 3).map(hint => (
                              <button
                                key={hint}
                                type="button"
                                disabled={parsing || demo}
                                onClick={() => setExpandPrompt(hint)}
                                className="pressable rounded-full border border-line/85 bg-white/75 px-3 py-1 text-left text-[11px] text-muted transition-colors hover:border-celadon/40 hover:text-celadon-deep disabled:opacity-50"
                              >
                                {hint}
                              </button>
                            ))}
                          </div>

                          <div className="flex items-center justify-end">
                            <button
                              type="button"
                              disabled={parsing || demo || !expandPrompt.trim()}
                              onClick={() => void handleRunCreator("expand")}
                              className="pressable inline-flex items-center gap-1.5 rounded-full bg-island px-4.5 py-2 text-xs font-medium text-white hover:bg-island/88 disabled:opacity-45"
                            >
                              <Sparkles className="size-3.5 text-apricot" />
                              <span>{parsing ? "细化生成中…" : "生成细致人设"}</span>
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="space-y-3">
                          <p className="text-[11px] leading-5 text-muted">
                            把已写好的人物小传、设定文档或 SillyTavern JSON 角色卡直接贴进来，一键解析回填进细节工坊。
                          </p>
                          <textarea
                            rows={3}
                            value={rawCardText}
                            disabled={parsing || demo}
                            onChange={e => setRawCardText(e.target.value)}
                            placeholder='直接粘贴设定长文或 JSON，例如：{"name": "沈知微", "call_user": "", "core": "..."}'
                            className="w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-wisteria/60 disabled:opacity-60 md:text-sm"
                          />
                          <div className="flex items-center justify-end">
                            <button
                              type="button"
                              disabled={parsing || demo || !rawCardText.trim()}
                              onClick={() => void handleRunCreator("parse")}
                              className="pressable inline-flex items-center gap-1.5 rounded-full bg-island px-4.5 py-2 text-xs font-medium text-white hover:bg-island/88 disabled:opacity-45"
                            >
                              <FileText className="size-3.5 text-apricot" />
                              <span>{parsing ? "解析整理中…" : "解析并填入"}</span>
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </section>

            {notice && (
              <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl bg-celadon-soft/80 px-4 py-3 text-xs text-celadon-deep">
                <span className="flex min-w-0 flex-1 items-start gap-2">
                  <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" />
                  <span className="leading-5">{notice}</span>
                </span>
                {!demo && dirty && (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void saveCurrentKernel()}
                    className="pressable shrink-0 rounded-full bg-celadon px-3.5 py-1 text-[11px] font-medium text-white hover:brightness-105 disabled:opacity-50"
                  >
                    {saving ? "保存中…" : "立即保存生效"}
                  </button>
                )}
              </div>
            )}

            {/* ==================== 第三层：默认折叠的「细节工坊」手风琴 ==================== */}
            <section className="glass-pill overflow-hidden rounded-3xl">
              <button
                type="button"
                aria-expanded={detailsOpen}
                onClick={() => setDetailsOpen(v => !v)}
                className="flex w-full items-center justify-between gap-3 px-4.5 py-4 text-left transition-colors hover:bg-white/40 sm:px-6"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <SlidersHorizontal className="size-4 text-celadon" />
                    <span className="text-sm font-medium text-ink">
                      {detailsOpen ? "收起精细调整" : "展开精细调整"}
                    </span>
                    <span className="rounded-full bg-celadon-soft/80 px-2 py-0.5 text-[10px] text-celadon-deep">
                      深描 {filledRichCount}/3 · 示范 {voiceSamples.length}/{LIMITS.voiceSamplesMax}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-faint">
                    日常作息 · 说话习惯与禁用词 · 小脾气软肋 · 示范对话 · 开场白
                  </p>
                </div>
                <ChevronDown
                  className={`size-4 shrink-0 text-muted transition-transform duration-200 ${
                    detailsOpen ? "rotate-180" : ""
                  }`}
                />
              </button>

              <AnimatePresence initial={false}>
                {detailsOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.24, ease: [0.23, 1, 0.32, 1] }}
                    className="overflow-hidden"
                  >
                    <div className="space-y-6 border-t border-line px-4.5 py-5 sm:px-6">
                      {/* 分组 1：性格底色 & 相处方式 */}
                      <div className="space-y-3.5">
                        <p className="text-xs font-semibold text-ink">1. 性格底色与相处方式</p>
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
                            onChange={e => {
                              setCore(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelCore}
                            placeholder="写写她的年龄、职业、脾气底色与性格棱角…"
                            className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>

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
                            onChange={e => {
                              setRelationship(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelRelationship}
                            placeholder="比如：从小住对门的青梅恋人、同频毒舌搭子、并肩而立的年上伴侣…"
                            className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>
                      </div>

                      {/* 分组 2：日常作息与小怪癖 */}
                      <div className="space-y-2.5 border-t border-line/70 pt-5">
                        <p className="text-xs font-semibold text-ink">2. 日常作息与小怪癖</p>
                        <label className="block text-xs text-muted">
                          <span className="flex items-center justify-between gap-2">
                            <span>具体作息、职业琐事、吃喝偏好与小习惯</span>
                            <span
                              className={`tabular-nums text-[11px] ${
                                lifeNotes.length >= LIMITS.kernelLifeNotes - 40
                                  ? "text-apricot-deep"
                                  : "text-faint"
                              }`}
                            >
                              {lifeNotes.length} / {LIMITS.kernelLifeNotes}
                            </span>
                          </span>
                          <textarea
                            rows={3}
                            value={lifeNotes}
                            onChange={e => {
                              setLifeNotes(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelLifeNotes}
                            placeholder="比如：几点上班、爱喝什么茶或咖啡、忌口、兜里常揣着什么、犯困时的小毛病…"
                            className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>
                      </div>

                      {/* 分组 3：说话指纹与禁用词 */}
                      <div className="space-y-2.5 border-t border-line/70 pt-5">
                        <p className="text-xs font-semibold text-ink">3. 说话指纹与禁用词</p>
                        <label className="block text-xs text-muted">
                          <span className="flex items-center justify-between gap-2">
                            <span>说话节奏、口癖、标点习惯，以及绝对禁用的词</span>
                            <span
                              className={`tabular-nums text-[11px] ${
                                speechStyle.length >= LIMITS.kernelSpeechStyle - 30
                                  ? "text-apricot-deep"
                                  : "text-faint"
                              }`}
                            >
                              {speechStyle.length} / {LIMITS.kernelSpeechStyle}
                            </span>
                          </span>
                          <textarea
                            rows={3}
                            value={speechStyle}
                            onChange={e => {
                              setSpeechStyle(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelSpeechStyle}
                            placeholder="比如：短句不用波浪号，口癖「啧/行吧」，禁用「抱抱/辛苦啦/绝绝子」…"
                            className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>
                      </div>

                      {/* 分组 4：小脾气、雷点与软肋 */}
                      <div className="space-y-2.5 border-t border-line/70 pt-5">
                        <p className="text-xs font-semibold text-ink">4. 小脾气、雷点与软肋</p>
                        <label className="block text-xs text-muted">
                          <span className="flex items-center justify-between gap-2">
                            <span>什么会踩雷、生气怎么反应、藏着的反差软肋</span>
                            <span
                              className={`tabular-nums text-[11px] ${
                                emotionalPattern.length >= LIMITS.kernelEmotionalPattern - 30
                                  ? "text-apricot-deep"
                                  : "text-faint"
                              }`}
                            >
                              {emotionalPattern.length} / {LIMITS.kernelEmotionalPattern}
                            </span>
                          </span>
                          <textarea
                            rows={3}
                            value={emotionalPattern}
                            onChange={e => {
                              setEmotionalPattern(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelEmotionalPattern}
                            placeholder="比如：最烦冷暴力敷衍，真气了怎么哄好，或者怕打雷、路痴、怕虫子这类反差…"
                            className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>
                      </div>

                      {/* 分组 5：说话示范（0~4 组） */}
                      <div className="space-y-2.5 border-t border-line/70 pt-5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <p className="text-xs font-semibold text-ink">
                              5. 说话示范（{voiceSamples.length} / {LIMITS.voiceSamplesMax} 组）
                            </p>
                            <p className="mt-0.5 text-[11px] text-faint">
                              仅作语气参考，不会当成真实聊过；用 @@@ 可示意像发微信一样分段停顿。
                            </p>
                          </div>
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
                            还没有示范对话；加 2~4 组不同情绪的日常对白（短回、拌嘴、安慰、聊琐事），她的口吻会稳很多。
                          </p>
                        ) : (
                          <div className="space-y-2.5">
                            {voiceSamples.map((sample, idx) => (
                              <div
                                key={idx}
                                className="space-y-2 rounded-2xl border border-line/85 bg-white/65 p-3.5"
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span className="text-[11px] font-medium text-muted">
                                    示范 {idx + 1}
                                  </span>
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
                                  placeholder="你说：比如「忘了带伞，困在地铁口了」"
                                  className="w-full rounded-xl border border-line bg-white/90 px-3 py-2 text-[16px] text-ink focus:border-celadon/60 md:text-sm"
                                />
                                <textarea
                                  rows={2}
                                  value={sample.assistant}
                                  onChange={e => updateVoiceSample(idx, "assistant", e.target.value)}
                                  maxLength={LIMITS.voiceSampleLine * 2}
                                  placeholder="她回：比如「啧，出门前不是提醒过你？原地等五分钟，我过来接你。」"
                                  className="w-full resize-none rounded-xl border border-line bg-white/90 px-3 py-2 text-[16px] leading-5 text-ink focus:border-celadon/60 md:text-sm"
                                />
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* 分组 6：相处小习惯 & 开场白 */}
                      <div className="space-y-3.5 border-t border-line/70 pt-5">
                        <p className="text-xs font-semibold text-ink">6. 相处小习惯与开场白</p>
                        <label className="block text-xs text-muted">
                          <span className="flex items-center justify-between gap-2">
                            <span>相处小习惯（每行一条，最多 {LIMITS.kernelPrinciples} 条）</span>
                            <span
                              className={`tabular-nums text-[11px] ${
                                principleCount > LIMITS.kernelPrinciples
                                  ? "font-medium text-lotus-deep"
                                  : "text-faint"
                              }`}
                            >
                              {principleCount} / {LIMITS.kernelPrinciples}
                            </span>
                          </span>
                          <textarea
                            rows={4}
                            value={principles}
                            onChange={e => {
                              setPrinciples(e.target.value);
                              setDirty(true);
                            }}
                            placeholder="每行写一条你们相处的默契小习惯…"
                            className="mt-1.5 w-full resize-none rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>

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
                            onChange={e => {
                              setGreeting(e.target.value);
                              setDirty(true);
                            }}
                            maxLength={LIMITS.kernelGreeting}
                            placeholder="聊天空着的时候，她会先对你说的一句日常开场…"
                            className="mt-1.5 w-full resize-none rounded-xl border border-line bg-white/85 px-3.5 py-2.5 text-[16px] leading-6 text-ink focus:border-celadon/60 md:text-sm"
                          />
                        </label>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </section>

            {/* 底部统一保存栏 */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-1">
              <p className="text-[11px] text-muted">
                {dirty ? "当前有未保存的改动，点右侧按钮立即生效。" : "所有设定仅存在你本机，随时可改。"}
              </p>
              <button
                type="submit"
                disabled={saving || demo}
                className={`pressable inline-flex items-center gap-2 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-6 py-2.5 text-xs font-medium text-white shadow-[0_8px_20px_-6px_rgba(61,143,125,0.55)] transition-all hover:brightness-105 disabled:opacity-50 ${
                  dirty && !demo ? "ring-4 ring-celadon/25" : ""
                }`}
              >
                <span>{saving ? "保存中…" : dirty ? "保存这些改动" : "保存她的档案"}</span>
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

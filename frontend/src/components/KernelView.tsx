import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { Download, Film, KeyRound, MapPin, ShieldCheck, Sparkles, Upload, Volume2, Wand2 } from "lucide-react";
import type { AppStateData, ClientLocation } from "@/lib/api";
import { KERNEL_PRESETS, LIMITS } from "@/lib/labels";

interface KernelViewProps {
  stateData: AppStateData | null;
  avatarSrc: string;
  clientLocation: ClientLocation | null;
  onSaveKernel: (payload: { name: string; core: string; principles: string[] }) => Promise<void>;
  onUploadAvatar: (file: File) => Promise<void>;
  onRequestLocation: () => void;
  onOpenSettings: () => void;
  onExportZip: () => Promise<void>;
}

export function KernelView({
  stateData,
  avatarSrc,
  clientLocation,
  onSaveKernel,
  onUploadAvatar,
  onRequestLocation,
  onOpenSettings,
  onExportZip,
}: KernelViewProps) {
  const syncedPrinciples = (stateData?.kernel.principles || []).join("\n");
  const [name, setName] = useState(stateData?.kernel.name || "旧识");
  const [core, setCore] = useState(stateData?.kernel.core || "");
  const [principles, setPrinciples] = useState(syncedPrinciples);
  const [saving, setSaving] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [exporting, setExporting] = useState(false);
  const avatarInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!stateData?.kernel) return;
    setName(stateData.kernel.name || "旧识");
    setCore(stateData.kernel.core || "");
    setPrinciples(syncedPrinciples);
  }, [stateData?.kernel.updated_at, stateData?.kernel.name, stateData?.kernel.core, syncedPrinciples]);

  const tools = stateData?.tools;
  const principleList = principles.split("\n").map(s => s.trim()).filter(Boolean);
  const principleCount = principleList.length;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, ease: [0.23, 1, 0.32, 1] }}
      className="h-full overflow-y-auto px-4 pt-20 pb-[calc(6.5rem+env(safe-area-inset-bottom))] sm:px-8 md:pb-24 md:pl-28"
    >
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-serif text-3xl text-ink">内核与感官</h2>
            <p className="mt-1.5 text-xs text-muted">
              常驻进脑子的只有极简内核、极少原理与未完话头；无演人剧本、无情绪打分、无自动魔改。
            </p>
          </div>
          <button
            type="button"
            disabled={exporting}
            onClick={async () => {
              if (exporting) return;
              setExporting(true);
              try {
                await onExportZip();
              } finally {
                setExporting(false);
              }
            }}
            className="pressable glass-pill inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-50"
          >
            <Download className="size-3.5 text-celadon" />
            <span>{exporting ? "打包导出中…" : "导出 V2 备份"}</span>
          </button>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          {/* 左卡：极简内核 */}
          <form
            onSubmit={async e => {
              e.preventDefault();
              if (saving) return;
              setSaving(true);
              try {
                await onSaveKernel({
                  name: name.trim() || "旧识",
                  core: core.trim(),
                  principles: principleList.slice(0, 5),
                });
              } finally {
                setSaving(false);
              }
            }}
            className="glass-pill space-y-4 rounded-3xl p-6"
          >
            <div className="flex items-center gap-4">
              <div className="relative size-16 overflow-hidden rounded-2xl border border-white bg-celadon-soft shadow-sm">
                {avatarSrc ? (
                  <img src={avatarSrc} alt="头像" className="h-full w-full object-cover" />
                ) : (
                  <div className="flex h-full w-full items-center justify-center font-serif text-2xl text-celadon-deep">
                    {(name || "旧").slice(0, 1)}
                  </div>
                )}
              </div>
              <div>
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
                  disabled={uploadingAvatar}
                  onClick={() => avatarInputRef.current?.click()}
                  className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white/80 px-3.5 py-1.5 text-xs text-ink hover:border-celadon/40 disabled:opacity-50"
                >
                  <Upload className="size-3.5 text-celadon" />
                  <span>{uploadingAvatar ? "上传中…" : "更换头像"}</span>
                </button>
                <p className="mt-1 text-[11px] text-faint">支持 PNG / JPG / WebP，仅存本地</p>
              </div>
            </div>

            <label className="block text-xs text-muted">
              名字
              <input
                value={name}
                onChange={e => setName(e.target.value)}
                maxLength={LIMITS.kernelName}
                required
                className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-sm text-ink focus:border-celadon/60"
              />
            </label>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2 text-xs text-muted">
                <span className="inline-flex items-center gap-1.5">
                  <Wand2 className="size-3.5 text-apricot-deep" />
                  <span>一键底色预设（点选填入，可自由修改后保存）</span>
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {KERNEL_PRESETS.map(preset => {
                  const matched = core.trim() === preset.core.trim();
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      title={preset.hint}
                      onClick={() => {
                        setCore(preset.core);
                        setPrinciples(preset.principles.join("\n"));
                      }}
                      className={`pressable rounded-full border px-3 py-1.5 text-[11.5px] font-medium ${
                        matched
                          ? "border-celadon/45 bg-celadon-soft text-celadon-deep"
                          : "border-line bg-white/75 text-muted hover:border-celadon/35 hover:text-ink"
                      }`}
                    >
                      {preset.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>极简内核（性格、口吻与相处质感，对模型只读）</span>
                <span
                  className={`tabular-nums text-[11px] ${
                    core.length >= LIMITS.kernelCore - 60 ? "text-apricot-deep" : "text-faint"
                  }`}
                >
                  {core.length} / {LIMITS.kernelCore}
                </span>
              </span>
              <textarea
                rows={5}
                value={core}
                onChange={e => setCore(e.target.value)}
                maxLength={LIMITS.kernelCore}
                placeholder="写下它和你的关系、说话习惯、小脾气或忌讳的腔调…"
                className="mt-1.5 w-full resize-y rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            <label className="block text-xs text-muted">
              <span className="flex items-center justify-between gap-2">
                <span>极少原理（每行一条，最多 {LIMITS.kernelPrinciples} 条）</span>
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
                className="mt-1.5 w-full resize-none rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-celadon/60"
              />
            </label>

            <button
              type="submit"
              disabled={saving}
              className="pressable inline-flex items-center gap-2 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-50"
            >
              <span>{saving ? "保存中…" : "保存内核"}</span>
            </button>
          </form>

          {/* 右卡：按需感官工具 */}
          <section className="glass-pill flex flex-col justify-between rounded-3xl p-6">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <ShieldCheck className="size-4 text-celadon" />
                <span>按需感官工具</span>
              </h3>
              <p className="mt-1.5 text-xs leading-6 text-muted">
                全部工具平时零 Prompt 存在感，只在聊天确实需要时由模型按需触发，并在顶部灵动岛给出轻柔反馈。
              </p>

              <div className="mt-5 divide-y divide-line">
                <div className="flex items-center justify-between gap-3 py-3 text-xs">
                  <span className="flex items-center gap-2 text-ink">
                    <Sparkles className="size-3.5 text-wisteria-deep" />
                    <span>按需世界书与回忆</span>
                  </span>
                  <span className="rounded-full bg-wisteria-soft px-2.5 py-0.5 text-[11px] font-medium text-wisteria-deep">
                    已就绪
                  </span>
                </div>
                <div className="flex items-center justify-between gap-3 py-3 text-xs">
                  <span className="flex items-center gap-2 text-ink">
                    <MapPin className="size-3.5 text-celadon" />
                    <span>位置与高德天气 / 周边</span>
                  </span>
                  <span className="text-right text-muted">
                    {tools?.amap_ready
                      ? clientLocation
                        ? "高德已就绪 · 已授权大致位置"
                        : tools.amap_city
                        ? `高德已就绪 · 兜底 ${tools.amap_city}`
                        : "高德已就绪 · 未授权定位"
                      : "未配置高德 Key"}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-3 py-3 text-xs">
                  <span className="flex items-center gap-2 text-ink">
                    <Film className="size-3.5 text-apricot-deep" />
                    <span>独立视觉模型（看图 / 看视频）</span>
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      tools?.vision_ready
                        ? "bg-apricot-soft text-apricot-deep"
                        : "bg-paper-warm text-muted"
                    }`}
                  >
                    {tools?.vision_ready ? stateData?.vision_model || "已就绪" : "未配置（链接仅读元数据）"}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-3 py-3 text-xs">
                  <span className="flex items-center gap-2 text-ink">
                    <Volume2 className="size-3.5 text-lotus-deep" />
                    <span>语音朗读（流式 TTS）</span>
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      tools?.tts_ready
                        ? "bg-celadon-soft text-celadon-deep"
                        : "bg-paper-warm text-muted"
                    }`}
                  >
                    {tools?.tts_ready
                      ? "已就绪"
                      : tools && !tools.tts_enabled
                      ? "已关闭（设置中可开启）"
                      : "未配置 TTS Key"}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-6 flex flex-wrap gap-2.5 border-t border-line pt-5">
              <button
                type="button"
                onClick={onRequestLocation}
                className="pressable inline-flex items-center gap-1.5 rounded-full border border-line bg-white/80 px-4 py-2 text-xs text-ink hover:border-celadon/40"
              >
                <MapPin className="size-3.5 text-celadon" />
                <span>授权浏览器大致位置</span>
              </button>
              <button
                type="button"
                onClick={onOpenSettings}
                className="pressable inline-flex items-center gap-1.5 rounded-full bg-island px-4 py-2 text-xs font-medium text-white hover:bg-island/88"
              >
                <KeyRound className="size-3.5 text-apricot" />
                <span>配置视觉模型 / 高德 / API Key</span>
              </button>
            </div>
          </section>
        </div>
      </div>
    </motion.div>
  );
}

import { useState } from "react";
import { motion } from "motion/react";
import { BookHeart, Plus, Sparkles, Trash2 } from "lucide-react";
import type { WorldEntry } from "@/lib/api";
import { LIMITS } from "@/lib/labels";

interface WorldNotebookSectionProps {
  entries: WorldEntry[];
  onAdd: (payload: { subject: string; aliases: string[]; content: string }) => Promise<void>;
  onDelete: (id: number) => Promise<void>;
  onSeedDefaults?: () => Promise<void>;
}

export function WorldNotebookSection({
  entries,
  onAdd,
  onDelete,
  onSeedDefaults,
}: WorldNotebookSectionProps) {
  const [subject, setSubject] = useState("");
  const [aliases, setAliases] = useState("");
  const [content, setContent] = useState("");
  const [adding, setAdding] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [seeding, setSeeding] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!content.trim() || adding) return;
    setAdding(true);
    try {
      await onAdd({
        subject: subject.trim(),
        aliases: aliases.split(/[,，]/).map(s => s.trim()).filter(Boolean),
        content: content.trim(),
      });
      setSubject("");
      setAliases("");
      setContent("");
    } catch {
      // 保留输入，错误已由上层提示
    } finally {
      setAdding(false);
    }
  }

  return (
    <div className="space-y-5">
      <form onSubmit={handleSubmit} className="glass-pill space-y-3 rounded-3xl p-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-[11.5px] text-muted">
            人、宠物或地方
            <input
              value={subject}
              disabled={adding}
              onChange={e => setSubject(e.target.value)}
              maxLength={LIMITS.worldSubject}
              placeholder="比如：北向画室、编辑老陈、芝麻（留空自动识别）"
              className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-wisteria/60 disabled:opacity-60"
            />
          </label>
          <label className="block text-[11.5px] text-muted">
            平时怎么叫它（可选）
            <input
              value={aliases}
              disabled={adding}
              onChange={e => setAliases(e.target.value)}
              maxLength={LIMITS.worldAliases}
              placeholder="逗号隔开，比如：老陈,责编"
              className="mt-1.5 w-full rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-wisteria/60 disabled:opacity-60"
            />
          </label>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row">
          <textarea
            rows={2}
            value={content}
            disabled={adding}
            onChange={e => setContent(e.target.value)}
            maxLength={LIMITS.worldContent}
            placeholder="写点关于它的小故事或细节，以后聊到时她自然能接上话…"
            className="min-h-[68px] flex-1 resize-none rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-wisteria/60 disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={adding || !content.trim()}
            className="pressable inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-45"
          >
            <Plus className="size-4" />
            <span>{adding ? "记下中…" : "写进小本本"}</span>
          </button>
        </div>
      </form>

      <div className="grid gap-3.5 sm:grid-cols-2">
        {entries.length === 0 ? (
          <div className="glass-pill col-span-full flex flex-col items-center justify-center rounded-3xl px-6 py-16 text-center">
            <BookHeart className="size-6 text-wisteria-deep/70" />
            <p className="mt-3 text-xs text-muted">
              共同小本本还空着，想让她记住的人、小猫或常去的小店都可以记在这里。
            </p>
            {onSeedDefaults && (
              <button
                type="button"
                disabled={seeding}
                onClick={async () => {
                  if (seeding) return;
                  setSeeding(true);
                  try {
                    await onSeedDefaults();
                  } finally {
                    setSeeding(false);
                  }
                }}
                className="pressable mt-5 inline-flex items-center gap-1.5 rounded-full border border-celadon/35 bg-celadon-soft/85 px-4.5 py-2 text-xs font-medium text-celadon-deep transition-colors hover:bg-celadon-soft disabled:opacity-50"
              >
                <Sparkles className="size-3.5" />
                <span>{seeding ? "正在载入…" : "载入沈知微的 12 条生活世界"}</span>
              </button>
            )}
          </div>
        ) : (
          entries.map(item => (
            <motion.article
              key={item.id}
              layout
              className="glass-pill flex flex-col justify-between gap-3 rounded-2xl p-5"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <h3 className="text-sm font-semibold text-ink">{item.subject}</h3>
                    {(item.aliases || []).map(a => (
                      <span
                        key={a}
                        className="rounded-full bg-wisteria-soft px-2 py-0.5 text-[10px] font-medium text-wisteria-deep"
                      >
                        {a}
                      </span>
                    ))}
                  </div>
                  <button
                    type="button"
                    disabled={deletingId === item.id}
                    onClick={async () => {
                      if (deletingId !== null) return;
                      setDeletingId(item.id);
                      try {
                        await onDelete(item.id);
                      } catch {
                        // 错误已由上层提示
                      } finally {
                        setDeletingId(null);
                      }
                    }}
                    className="pressable rounded-lg p-1 text-faint hover:bg-lotus-soft hover:text-lotus-deep disabled:opacity-40"
                    title="删掉这条"
                    aria-label={`删掉 ${item.subject}`}
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                </div>
                <p className="mt-2.5 whitespace-pre-wrap text-xs leading-6 text-muted">
                  {item.content || item.text}
                </p>
              </div>
            </motion.article>
          ))
        )}
      </div>
    </div>
  );
}

export const WorldView = WorldNotebookSection;

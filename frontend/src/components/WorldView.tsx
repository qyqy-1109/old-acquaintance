import { useState } from "react";
import { motion } from "motion/react";
import { BookOpen, Plus, Trash2 } from "lucide-react";
import type { WorldEntry } from "@/lib/api";

interface WorldViewProps {
  entries: WorldEntry[];
  onAdd: (payload: { subject: string; aliases: string[]; content: string }) => Promise<void>;
  onDelete: (id: number) => Promise<void>;
}

export function WorldView({ entries, onAdd, onDelete }: WorldViewProps) {
  const [subject, setSubject] = useState("");
  const [aliases, setAliases] = useState("");
  const [content, setContent] = useState("");
  const [adding, setAdding] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);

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
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, ease: [0.23, 1, 0.32, 1] }}
      className="h-full overflow-y-auto px-4 pt-20 pb-[calc(6.5rem+env(safe-area-inset-bottom))] sm:px-8 md:pb-24 md:pl-28"
    >
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 className="font-serif text-3xl text-ink">世界书</h2>
            <p className="mt-1.5 text-xs text-muted">
              平时零存在感、不占常驻上下文；仅当聊到实体/别名或模型按需查阅时悄然召回（共 {entries.length} 条）。
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="glass-pill space-y-3 rounded-3xl p-5">
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              value={subject}
              disabled={adding}
              onChange={e => setSubject(e.target.value)}
              maxLength={32}
              placeholder="实体 / 主题名（如：年糕、成都老家；留空自动提取）"
              className="rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-wisteria/60 disabled:opacity-60"
            />
            <input
              value={aliases}
              disabled={adding}
              onChange={e => setAliases(e.target.value)}
              maxLength={120}
              placeholder="触发别名（逗号分隔，如：橘猫,猫）"
              className="rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs text-ink focus:border-wisteria/60 disabled:opacity-60"
            />
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <textarea
              rows={2}
              value={content}
              disabled={adding}
              onChange={e => setContent(e.target.value)}
              maxLength={600}
              placeholder="写下一条只在相关时才浮现的背景设定…"
              className="min-h-[68px] flex-1 resize-none rounded-xl border border-line bg-white/80 px-3.5 py-2.5 text-xs leading-6 text-ink focus:border-wisteria/60 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={adding || !content.trim()}
              className="pressable inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-45"
            >
              <Plus className="size-4" />
              <span>{adding ? "添加中…" : "添加设定"}</span>
            </button>
          </div>
        </form>

        <div className="grid gap-3.5 sm:grid-cols-2">
          {entries.length === 0 ? (
            <div className="glass-pill col-span-full flex flex-col items-center justify-center rounded-3xl py-16 text-center">
              <BookOpen className="size-6 text-wisteria-deep/70" />
              <p className="mt-3 text-xs text-muted">世界书还空着，需要沉淀共同背景时再写也不迟。</p>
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
                      title="删除设定"
                      aria-label={`删除世界书条目 ${item.subject}`}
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
    </motion.div>
  );
}

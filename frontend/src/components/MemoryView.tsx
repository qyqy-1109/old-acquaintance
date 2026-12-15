import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, Clock3, HeartPulse, Plus, ShieldAlert, Sparkles, Trash2 } from "lucide-react";
import type { AppStateData, MemoryItem } from "@/lib/api";

interface MemoryViewProps {
  stateData: AppStateData | null;
  memories: MemoryItem[];
  filter: "" | "fact" | "constraint";
  onFilterChange: (kind: "" | "fact" | "constraint") => void;
  onCreateLoop: (topic: string, summary: string) => Promise<void>;
  onCloseLoop: (id: number) => Promise<void>;
  onAddMemory: (text: string, kind: "fact" | "constraint") => Promise<void>;
  onDeleteMemory: (id: number) => Promise<void>;
  onAudit: () => Promise<void>;
}

const LAYER_LABELS: Record<string, string> = {
  storage: "存储层",
  memory: "记忆库",
  memory_write: "记忆写入",
  summary: "对话摘要",
  recall: "按需召回",
  tools: "感官工具",
  vision: "视觉解析",
  sensory: "环境感官",
};

export function MemoryView({
  stateData,
  memories,
  filter,
  onFilterChange,
  onCreateLoop,
  onCloseLoop,
  onAddMemory,
  onDeleteMemory,
  onAudit,
}: MemoryViewProps) {
  const [topic, setTopic] = useState("");
  const [summary, setSummary] = useState("");
  const [memText, setMemText] = useState("");
  const [memKind, setMemKind] = useState<"fact" | "constraint">("fact");

  const [auditing, setAuditing] = useState(false);
  const [creatingLoop, setCreatingLoop] = useState(false);
  const [closingLoopId, setClosingLoopId] = useState<number | null>(null);
  const [addingMem, setAddingMem] = useState(false);
  const [deletingMemId, setDeletingMemId] = useState<number | null>(null);

  const loops = stateData?.open_loops || [];
  const issues = stateData?.memory_issues || [];
  const layers = stateData?.layers || {};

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
            <h2 className="font-serif text-3xl text-ink">记忆与未完话头</h2>
            <p className="mt-1.5 text-xs text-muted">
              硬约束与少数未完话头常驻脑区；其余长期事实平时零负担，聊到需要时按需召回。
            </p>
          </div>
          <button
            type="button"
            disabled={auditing}
            onClick={async () => {
              if (auditing) return;
              setAuditing(true);
              try {
                await onAudit();
              } catch {
                // 错误已由上层统一提示
              } finally {
                setAuditing(false);
              }
            }}
            className="pressable glass-pill inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-medium text-ink hover:border-celadon/40 disabled:opacity-50"
          >
            <HeartPulse className="size-3.5 text-celadon" />
            <span>{auditing ? "体检中…" : "离线体检"}</span>
          </button>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          {/* 左卡：未完话头 */}
          <section className="glass-pill flex flex-col rounded-3xl p-6">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <Clock3 className="size-4 text-apricot-deep" />
                <span>未完话头</span>
              </h3>
              <span className="rounded-full bg-apricot-soft px-2.5 py-0.5 text-[11px] font-medium text-apricot-deep">
                {loops.length} / 5 常驻
              </span>
            </div>

            <div className="mt-4 flex-1 divide-y divide-line">
              <AnimatePresence initial={false}>
                {loops.length === 0 ? (
                  <p className="py-10 text-center text-xs text-faint">当前没有挂起话头，常驻脑区非常清爽。</p>
                ) : (
                  loops.map(lp => (
                    <motion.div
                      key={lp.id}
                      layout
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, x: 16 }}
                      transition={{ duration: 0.2 }}
                      className="flex items-start justify-between gap-3 py-3.5"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-ink">
                          {lp.topic}
                          {lp.due_date && (
                            <span className="ml-2 rounded-md bg-apricot-soft px-1.5 py-0.5 text-[10px] font-medium text-apricot-deep">
                              {lp.due_date}
                            </span>
                          )}
                        </p>
                        {lp.summary && lp.summary !== lp.topic && (
                          <p className="mt-0.5 text-xs leading-6 text-muted">{lp.summary}</p>
                        )}
                      </div>
                      <button
                        type="button"
                        disabled={closingLoopId === lp.id}
                        onClick={async () => {
                          if (closingLoopId !== null) return;
                          setClosingLoopId(lp.id);
                          try {
                            await onCloseLoop(lp.id);
                          } catch {
                            // 错误已由上层统一提示
                          } finally {
                            setClosingLoopId(null);
                          }
                        }}
                        className="pressable inline-flex shrink-0 items-center gap-1 rounded-full border border-line bg-white/80 px-3 py-1 text-xs text-muted hover:border-celadon/40 hover:text-celadon-deep disabled:opacity-45"
                      >
                        <Check className="size-3" />
                        <span>{closingLoopId === lp.id ? "处理中…" : "结案"}</span>
                      </button>
                    </motion.div>
                  ))
                )}
              </AnimatePresence>
            </div>

            <form
              onSubmit={async e => {
                e.preventDefault();
                if (!topic.trim() || creatingLoop) return;
                setCreatingLoop(true);
                try {
                  await onCreateLoop(topic.trim(), summary.trim() || topic.trim());
                  setTopic("");
                  setSummary("");
                } catch {
                  // 保留输入，错误已由上层提示
                } finally {
                  setCreatingLoop(false);
                }
              }}
              className="mt-4 space-y-2 border-t border-line pt-4"
            >
              <input
                value={topic}
                disabled={creatingLoop}
                onChange={e => setTopic(e.target.value)}
                maxLength={40}
                placeholder="新挂起话头（如：周五医院体检）"
                className="w-full rounded-xl border border-line bg-white/75 px-3.5 py-2 text-xs text-ink focus:border-celadon/50 disabled:opacity-60"
              />
              <div className="flex gap-2">
                <input
                  value={summary}
                  disabled={creatingLoop}
                  onChange={e => setSummary(e.target.value)}
                  maxLength={160}
                  placeholder="一句简述（可选）"
                  className="min-w-0 flex-1 rounded-xl border border-line bg-white/75 px-3.5 py-2 text-xs text-ink focus:border-celadon/50 disabled:opacity-60"
                />
                <button
                  type="submit"
                  disabled={creatingLoop || !topic.trim()}
                  className="pressable inline-flex shrink-0 items-center gap-1 rounded-xl bg-celadon px-3.5 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
                >
                  <Plus className="size-3.5" />
                  <span>{creatingLoop ? "挂起中…" : "挂起"}</span>
                </button>
              </div>
            </form>
          </section>

          {/* 右卡：硬约束与长期事实 */}
          <section className="glass-pill flex flex-col rounded-3xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <Sparkles className="size-4 text-wisteria-deep" />
                <span>硬约束与长期事实</span>
              </h3>
              <div className="inline-flex rounded-full bg-paper-warm/90 p-0.5 text-[11px]">
                {([["", "全部"], ["constraint", "硬约束"], ["fact", "事实"]] as const).map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => onFilterChange(val)}
                    className={`pressable relative rounded-full px-3 py-1 ${
                      filter === val ? "font-medium text-ink" : "text-muted"
                    }`}
                  >
                    {filter === val && (
                      <motion.span
                        layoutId="mem-filter-pill"
                        transition={{ type: "spring", duration: 0.3, bounce: 0 }}
                        className="absolute inset-0 rounded-full bg-white shadow-xs"
                      />
                    )}
                    <span className="relative z-10">{label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-4 max-h-[460px] flex-1 divide-y divide-line overflow-y-auto pr-1">
              {memories.length === 0 ? (
                <p className="py-10 text-center text-xs text-faint">暂无记录，聊出稳定事实时会自动沉淀在这里。</p>
              ) : (
                memories.map(m => (
                  <div key={m.id} className="flex items-start justify-between gap-3 py-3">
                    <div className="min-w-0 text-xs leading-6 text-ink">
                      <span
                        className={`mr-2 inline-block rounded-md px-1.5 py-0.5 text-[10px] font-medium ${
                          m.kind === "constraint"
                            ? "bg-lotus-soft text-lotus-deep"
                            : "bg-celadon-soft text-celadon-deep"
                        }`}
                      >
                        {m.kind === "constraint" ? "硬约束" : "事实"}
                      </span>
                      <span>{m.text}</span>
                    </div>
                    <button
                      type="button"
                      disabled={deletingMemId === m.id}
                      onClick={async () => {
                        if (deletingMemId !== null) return;
                        setDeletingMemId(m.id);
                        try {
                          await onDeleteMemory(m.id);
                        } catch {
                          // 错误已由上层统一提示
                        } finally {
                          setDeletingMemId(null);
                        }
                      }}
                      className="pressable shrink-0 rounded-lg p-1 text-faint hover:bg-lotus-soft hover:text-lotus-deep disabled:opacity-40"
                      title="归档移除"
                      aria-label="归档移除记忆"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>

            <form
              onSubmit={async e => {
                e.preventDefault();
                if (!memText.trim() || addingMem) return;
                setAddingMem(true);
                try {
                  await onAddMemory(memText.trim(), memKind);
                  setMemText("");
                } catch {
                  // 保留输入，错误已由上层提示
                } finally {
                  setAddingMem(false);
                }
              }}
              className="mt-4 flex gap-2 border-t border-line pt-4"
            >
              <input
                value={memText}
                disabled={addingMem}
                onChange={e => setMemText(e.target.value)}
                maxLength={240}
                placeholder="手动记一条事实或硬底线…"
                className="min-w-0 flex-1 rounded-xl border border-line bg-white/75 px-3.5 py-2 text-xs text-ink focus:border-celadon/50 disabled:opacity-60"
              />
              <select
                aria-label="记忆类型"
                disabled={addingMem}
                value={memKind}
                onChange={e => setMemKind(e.target.value as "fact" | "constraint")}
                className="inline-flex shrink-0 rounded-xl border border-line bg-white/75 px-2.5 py-2 text-xs text-ink disabled:opacity-60"
              >
                <option value="fact">事实</option>
                <option value="constraint">硬约束</option>
              </select>
              <button
                type="submit"
                disabled={addingMem || !memText.trim()}
                aria-label="添加记忆"
                title="添加记忆"
                className="pressable inline-flex shrink-0 items-center gap-1 rounded-xl bg-celadon px-3.5 py-2 text-xs font-medium text-white hover:bg-celadon-deep disabled:opacity-45"
              >
                <Plus className="size-3.5" />
              </button>
            </form>
          </section>
        </div>

        {/* 体检异常与 4 层运行健康 */}
        {issues.length > 0 && (
          <div className="space-y-2">
            {issues.map((iss, idx) => (
              <div
                key={idx}
                className="flex items-center gap-2.5 rounded-2xl border border-lotus/25 bg-lotus-soft/85 px-4 py-3 text-xs text-lotus-deep"
              >
                <ShieldAlert className="size-4 shrink-0" />
                <span>{iss.message}</span>
              </div>
            ))}
          </div>
        )}

        <div className="glass-pill grid gap-3 rounded-2xl px-5 py-4 sm:grid-cols-4">
          {Object.entries(layers).map(([key, info]) => (
            <div key={key} className="text-xs">
              <p className="text-[11px] tracking-wide text-faint">{LAYER_LABELS[key] || key}</p>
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
      </div>
    </motion.div>
  );
}

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { BookHeart, Check, Clock3, Heart, Plus, Trash2 } from "lucide-react";
import type { AppStateData, MemoryItem } from "@/lib/api";
import { LIMITS } from "@/lib/labels";
import { WorldNotebookSection } from "@/components/WorldView";

export type MemoryTab = "loops" | "memories" | "world";

interface MemoryViewProps {
  stateData: AppStateData | null;
  memories: MemoryItem[];
  filter: "" | "fact" | "constraint";
  requestedTab?: { tab: MemoryTab; nonce: number } | null;
  onFilterChange: (kind: "" | "fact" | "constraint") => void;
  onCreateLoop: (topic: string, summary: string) => Promise<void>;
  onCloseLoop: (id: number) => Promise<void>;
  onAddMemory: (text: string, kind: "fact" | "constraint") => Promise<void>;
  onDeleteMemory: (id: number) => Promise<void>;
  onAddWorld: (payload: { subject: string; aliases: string[]; content: string }) => Promise<void>;
  onDeleteWorld: (id: number) => Promise<void>;
  onSeedWorld?: () => Promise<void>;
}

const MEMORY_TABS: Array<{ id: MemoryTab; label: string; Icon: typeof Clock3 }> = [
  { id: "loops", label: "惦记的事", Icon: Clock3 },
  { id: "memories", label: "她记得的你", Icon: Heart },
  { id: "world", label: "共同小本本", Icon: BookHeart },
];

export function MemoryView({
  stateData,
  memories,
  filter,
  requestedTab,
  onFilterChange,
  onCreateLoop,
  onCloseLoop,
  onAddMemory,
  onDeleteMemory,
  onAddWorld,
  onDeleteWorld,
  onSeedWorld,
}: MemoryViewProps) {
  const [tab, setTab] = useState<MemoryTab>(requestedTab?.tab || "loops");
  const [topic, setTopic] = useState("");
  const [summary, setSummary] = useState("");
  const [memText, setMemText] = useState("");
  const [memKind, setMemKind] = useState<"fact" | "constraint">("fact");

  const [creatingLoop, setCreatingLoop] = useState(false);
  const [closingLoopId, setClosingLoopId] = useState<number | null>(null);
  const [addingMem, setAddingMem] = useState(false);
  const [deletingMemId, setDeletingMemId] = useState<number | null>(null);

  useEffect(() => {
    if (requestedTab?.tab) {
      setTab(requestedTab.tab);
    }
  }, [requestedTab]);

  const loops = stateData?.open_loops || [];
  const worldEntries = stateData?.world || [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.34, ease: [0.23, 1, 0.32, 1] }}
      className="touch-scroll h-full overflow-y-auto px-4 pt-[calc(4.75rem+env(safe-area-inset-top))] pb-[calc(6.25rem+env(safe-area-inset-bottom))] sm:px-8 md:pt-20 md:pb-12 md:pl-28"
    >
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-serif text-3xl text-ink">我们的回忆</h2>
            <p className="mt-1.5 text-xs text-muted">
              那些惦记着的事、她悄悄记住的你的喜好，还有你们常提起的人和地方，都安静收在这里。
            </p>
          </div>
        </div>

        {/* Plan E 滑动分段胶囊 */}
        <div className="glass-pill inline-flex max-w-full flex-wrap items-center gap-1 rounded-full p-1.5">
          {MEMORY_TABS.map(({ id, label, Icon }) => {
            const active = tab === id;
            const count =
              id === "loops" ? loops.length : id === "world" ? worldEntries.length : 0;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`pressable relative inline-flex items-center gap-1.5 rounded-full px-3 py-2 text-xs transition-colors sm:px-4 ${
                  active ? "font-medium text-celadon-deep" : "text-muted hover:text-ink"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="memory-section-pill"
                    transition={{ type: "spring", duration: 0.34, bounce: 0 }}
                    className="absolute inset-0 rounded-full bg-celadon-soft/95 shadow-[inset_0_1px_0_rgba(255,255,255,0.9)]"
                  />
                )}
                <Icon className="relative z-10 size-3.5" />
                <span className="relative z-10">{label}</span>
                {count > 0 && (
                  <span className="relative z-10 rounded-full bg-white/80 px-1.5 py-0.2 text-[10px] tabular-nums text-muted">
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <AnimatePresence mode="wait" initial={false}>
          {tab === "loops" && (
            <motion.section
              key="tab-loops"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
              className="glass-pill flex flex-col rounded-3xl p-4.5 sm:p-6"
            >
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <Clock3 className="size-4 text-apricot-deep" />
                    <span>惦记的事</span>
                  </h3>
                  <p className="mt-1 text-xs text-muted">
                    还没忙完或答应要做的事，记在这里，聊天时她会记挂着提醒你。
                  </p>
                </div>
              </div>

              <div className="mt-5 divide-y divide-line">
                <AnimatePresence initial={false}>
                  {loops.length === 0 ? (
                    <p className="py-12 text-center text-xs text-faint">
                      眼下没有挂在心上的待办，想到什么随时记下来。
                    </p>
                  ) : (
                    loops.map(lp => (
                      <motion.div
                        key={lp.id}
                        layout
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, x: 16 }}
                        transition={{ duration: 0.2 }}
                        className="flex items-start justify-between gap-3 py-4"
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
                            <p className="mt-1 text-xs leading-6 text-muted">{lp.summary}</p>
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
                          className="pressable inline-flex shrink-0 items-center gap-1 rounded-full border border-line bg-white/80 px-3.5 py-1.5 text-xs text-muted hover:border-celadon/40 hover:text-celadon-deep disabled:opacity-45"
                        >
                          <Check className="size-3" />
                          <span>{closingLoopId === lp.id ? "处理中…" : "办完啦"}</span>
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
                className="mt-5 space-y-2.5 border-t border-line pt-5"
              >
                <input
                  value={topic}
                  disabled={creatingLoop}
                  onChange={e => setTopic(e.target.value)}
                  maxLength={LIMITS.loopTopic}
                  placeholder="最近惦记着什么事？（如：周六带年糕打疫苗）"
                  className="w-full rounded-xl border border-line bg-white/75 px-3.5 py-2.5 text-xs text-ink focus:border-celadon/50 disabled:opacity-60"
                />
                <div className="flex gap-2">
                  <input
                    value={summary}
                    disabled={creatingLoop}
                    onChange={e => setSummary(e.target.value)}
                    maxLength={LIMITS.loopSummary}
                    placeholder="补一句细节（可选）"
                    className="min-w-0 flex-1 rounded-xl border border-line bg-white/75 px-3.5 py-2.5 text-xs text-ink focus:border-celadon/50 disabled:opacity-60"
                  />
                  <button
                    type="submit"
                    disabled={creatingLoop || !topic.trim()}
                    className="pressable inline-flex shrink-0 items-center gap-1 rounded-xl bg-gradient-to-br from-celadon to-celadon-light px-4 py-2 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-45"
                  >
                    <Plus className="size-3.5" />
                    <span>{creatingLoop ? "记下中…" : "记下来"}</span>
                  </button>
                </div>
              </form>
            </motion.section>
          )}

          {tab === "memories" && (
            <motion.section
              key="tab-memories"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
              className="glass-pill flex flex-col rounded-3xl p-4.5 sm:p-6"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                    <Heart className="size-4 text-lotus-deep" />
                    <span>她记得的你</span>
                  </h3>
                  <p className="mt-1 text-xs text-muted">
                    平时聊天里提到的小习惯、喜好和你们的相处小约定，都会慢慢留在这里。
                  </p>
                </div>

                <div className="inline-flex rounded-full bg-paper-warm/90 p-0.5 text-[11px]">
                  {([["", "全部"], ["constraint", "相处小约定"], ["fact", "生活小事"]] as const).map(([val, label]) => (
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

              <div className="touch-scroll mt-5 max-h-[460px] divide-y divide-line overflow-y-auto pr-1">
                {memories.length === 0 ? (
                  <p className="py-12 text-center text-xs text-faint">
                    这里还空着呢，多和她聊聊天，关于你的小事就会慢慢记下来。
                  </p>
                ) : (
                  memories.map(m => (
                    <div key={m.id} className="flex items-start justify-between gap-3 py-3.5">
                      <div className="min-w-0 text-xs leading-6 text-ink">
                        <span
                          className={`mr-2 inline-block rounded-md px-2 py-0.5 text-[10px] font-medium ${
                            m.kind === "constraint"
                              ? "bg-lotus-soft text-lotus-deep"
                              : "bg-celadon-soft text-celadon-deep"
                          }`}
                        >
                          {m.kind === "constraint" ? "相处小约定" : "生活小事"}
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
                        className="pressable inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-[11px] text-faint hover:bg-lotus-soft hover:text-lotus-deep disabled:opacity-40"
                        title="忘掉这条"
                        aria-label="忘掉这条回忆"
                      >
                        <Trash2 className="size-3" />
                        <span className="hidden sm:inline">忘掉这条</span>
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
                className="mt-5 flex flex-wrap gap-2 border-t border-line pt-5 sm:flex-nowrap"
              >
                <input
                  value={memText}
                  disabled={addingMem}
                  onChange={e => setMemText(e.target.value)}
                  maxLength={LIMITS.memoryText}
                  placeholder="想让她记住的一件生活小事，或一个小约定…"
                  className="w-full min-w-0 rounded-xl border border-line bg-white/75 px-3.5 py-2.5 text-xs text-ink focus:border-celadon/50 disabled:opacity-60 sm:w-auto sm:flex-1"
                />
                <select
                  aria-label="回忆分类"
                  disabled={addingMem}
                  value={memKind}
                  onChange={e => setMemKind(e.target.value as "fact" | "constraint")}
                  className="inline-flex shrink-0 rounded-xl border border-line bg-white/75 px-3 py-2 text-xs text-ink disabled:opacity-60"
                >
                  <option value="fact">生活小事</option>
                  <option value="constraint">相处小约定</option>
                </select>
                <button
                  type="submit"
                  disabled={addingMem || !memText.trim()}
                  aria-label="记下来"
                  title="记下来"
                  className="pressable inline-flex shrink-0 items-center gap-1 rounded-xl bg-gradient-to-br from-celadon to-celadon-light px-4 py-2 text-xs font-medium text-white shadow-sm hover:brightness-105 disabled:opacity-45"
                >
                  <Plus className="size-3.5" />
                  <span>记下来</span>
                </button>
              </form>
            </motion.section>
          )}

          {tab === "world" && (
            <motion.div
              key="tab-world"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
            >
              <WorldNotebookSection
                entries={worldEntries}
                onAdd={onAddWorld}
                onDelete={onDeleteWorld}
                onSeedDefaults={onSeedWorld}
              />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

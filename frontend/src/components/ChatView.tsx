import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowDown,
  ArrowUp,
  Check,
  ChevronRight,
  Copy,
  Film,
  Image as ImageIcon,
  MapPin,
  MessageSquareWarning,
  Paperclip,
  Square,
  Trash2,
  X,
} from "lucide-react";
import type { ClientLocation, MediaAttachment } from "@/lib/api";

export interface DisplayMessage {
  id: string;
  seq?: number;
  role: "user" | "assistant";
  bubbles: string[];
  attachments?: MediaAttachment[];
  recalled?: Array<{ subject?: string; text?: string }>;
  tools?: Array<{ name: string; ok: boolean; summary?: string }>;
  pendingLabel?: string;
}

interface ChatViewProps {
  messages: DisplayMessage[];
  sending: boolean;
  demo: boolean;
  draft: string;
  onDraftChange: (text: string) => void;
  attachments: MediaAttachment[];
  clientLocation: ClientLocation | null;
  onSend: (text: string) => void;
  onStop: () => void;
  onUploadFile: (file: File) => void;
  onRemoveAttachment: (id: string) => void;
  onRequestLocation: () => void;
  onDeleteMessage: (seq: number) => void;
  onOpenFeedback: () => void;
  onCopy: (text: string) => Promise<boolean> | boolean;
}

function dotColorForTrace(name: string): string {
  if (name.includes("weather")) return "#56aa96";
  if (name.includes("video") || name.includes("image")) return "#e5954a";
  if (name.includes("world") || name.includes("memory")) return "#a586c4";
  return "#d98594";
}

function labelForTrace(name: string): string {
  const map: Record<string, string> = {
    get_weather: "天气查询",
    search_places: "附近地点",
    get_location: "位置确认",
    watch_video: "视频解析",
    view_image: "图片理解",
    recall_memory: "记忆与世界书",
    world: "世界书",
  };
  return map[name] || name;
}

export function ChatView({
  messages,
  sending,
  demo,
  draft,
  onDraftChange,
  attachments,
  clientLocation,
  onSend,
  onStop,
  onUploadFile,
  onRemoveAttachment,
  onRequestLocation,
  onDeleteMessage,
  onOpenFeedback,
  onCopy,
}: ChatViewProps) {
  const [dragging, setDragging] = useState(false);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [openTraceIds, setOpenTraceIds] = useState<Record<string, boolean>>({});

  const scrollRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const nearBottomRef = useRef(true);
  const forceScrollRef = useRef(true);
  const initialMountRef = useRef(true);
  const dragDepthRef = useRef(0);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) window.clearTimeout(copyTimerRef.current);
    };
  }, []);

  useEffect(() => {
    if (textareaRef.current) {
      autoResize(textareaRef.current);
    }
  }, [draft]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (!nearBottomRef.current && !forceScrollRef.current) return;
    const useInstant = sending || initialMountRef.current;
    forceScrollRef.current = false;
    initialMountRef.current = false;
    if (useInstant) {
      el.scrollTop = el.scrollHeight;
    } else {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages, sending]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) return;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 96;
    nearBottomRef.current = near;
    setShowScrollBottom(!near);
  }

  function scrollToBottom() {
    const el = scrollRef.current;
    if (!el) return;
    nearBottomRef.current = true;
    setShowScrollBottom(false);
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }

  function autoResize(el: HTMLTextAreaElement) {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 148)}px`;
  }

  function submit() {
    if ((!draft.trim() && !attachments.length) || sending || demo) return;
    const text = draft;
    onDraftChange("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    nearBottomRef.current = true;
    forceScrollRef.current = true;
    setShowScrollBottom(false);
    onSend(text);
  }

  function handleDragEnter(e: React.DragEvent) {
    e.preventDefault();
    if (demo) return;
    dragDepthRef.current += 1;
    setDragging(true);
  }

  function handleDragOver(e: React.DragEvent) {
    e.preventDefault();
  }

  function handleDragLeave(e: React.DragEvent) {
    e.preventDefault();
    if (demo) return;
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) setDragging(false);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    dragDepthRef.current = 0;
    setDragging(false);
    if (demo) return;
    const files = Array.from(e.dataTransfer.files || []);
    for (const file of files) {
      onUploadFile(file);
    }
  }

  function handlePaste(e: React.ClipboardEvent<HTMLTextAreaElement>) {
    if (demo) return;
    const items = Array.from(e.clipboardData?.items || []);
    const mediaFiles: File[] = [];
    for (const item of items) {
      if (item.kind !== "file") continue;
      const file = item.getAsFile();
      if (file && (file.type.startsWith("image/") || file.type.startsWith("video/"))) {
        mediaFiles.push(file);
      }
    }
    if (mediaFiles.length === 0) {
      const files = Array.from(e.clipboardData?.files || []).filter(
        f => f.type.startsWith("image/") || f.type.startsWith("video/"),
      );
      mediaFiles.push(...files);
    }
    if (mediaFiles.length > 0) {
      const hasPlainText = Boolean(e.clipboardData?.getData("text/plain"));
      if (!hasPlainText) e.preventDefault();
      for (const file of mediaFiles) {
        onUploadFile(file);
      }
    }
  }

  async function handleCopyMessage(msgId: string, text: string) {
    const ok = await onCopy(text);
    if (!ok) return;
    setCopiedId(msgId);
    if (copyTimerRef.current) window.clearTimeout(copyTimerRef.current);
    copyTimerRef.current = window.setTimeout(() => {
      setCopiedId(curr => (curr === msgId ? null : curr));
    }, 1500);
  }

  return (
    <div
      className="relative flex h-full w-full flex-col"
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {/* 对话主滚动区：大留白单栏呼吸感 */}
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="min-h-0 flex-1 overflow-y-auto px-4 pt-20 pb-[calc(12rem+env(safe-area-inset-bottom))] sm:px-8 md:pb-36 md:pl-24"
        role="log"
        aria-label="对话记录"
      >
        <div className="mx-auto flex w-full max-w-[740px] flex-col gap-6">
          {messages.length === 0 ? (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: [0.23, 1, 0.32, 1] }}
              className="flex min-h-[52vh] flex-col items-center justify-center text-center"
            >
              <p className="font-serif text-2xl tracking-[0.12em] text-ink/85">
                晴日刚好，随时坐下聊聊
              </p>
              <p className="mt-3 max-w-md text-xs leading-6 text-muted">
                平时零打扰、无预设剧本；聊到天气、附近地点、视频链接或拖入图片短视频时，感官工具会悄然亮起。
              </p>
            </motion.div>
          ) : (
            messages.map(msg => {
              const isUser = msg.role === "user";
              const fullText = msg.bubbles.filter(b => b.trim()).join("\n\n");
              const isCopied = copiedId === msg.id;
              const traceItems: Array<{ key: string; label: string; detail: string; color: string }> = [];
              for (const r of msg.recalled || []) {
                traceItems.push({
                  key: "world",
                  label: "世界书",
                  detail: `${r.subject ? `${r.subject}：` : ""}${r.text || ""}`,
                  color: dotColorForTrace("world"),
                });
              }
              for (const t of msg.tools || []) {
                traceItems.push({
                  key: t.name,
                  label: labelForTrace(t.name),
                  detail: t.summary || (t.ok ? "已完成" : "未查到"),
                  color: dotColorForTrace(t.name),
                });
              }
              const traceOpen = Boolean(openTraceIds[msg.id]);

              return (
                <motion.div
                  key={msg.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
                  className={`group/msg flex flex-col gap-2 ${isUser ? "items-end" : "items-start"}`}
                >
                  {/* 气泡列表（支持真实多气泡自然分段，纯 GPU opacity + y） */}
                  {msg.bubbles.map((text, bIdx) => (
                    <motion.div
                      key={`${msg.id}-${bIdx}`}
                      initial={bIdx > 0 ? { opacity: 0, y: 8 } : false}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.26, ease: [0.23, 1, 0.32, 1] }}
                      className={`max-w-[84%] sm:max-w-[78%] ${
                        isUser
                          ? "celadon-bubble rounded-[22px] rounded-br-[8px] px-4.5 py-3 text-[14.5px] leading-relaxed"
                          : "glass-bubble rounded-[22px] rounded-bl-[8px] px-4.5 py-3 text-[14.5px] leading-[1.85] text-ink"
                      }`}
                    >
                      <div className="whitespace-pre-wrap break-words">
                        {text || (
                          <span className="inline-flex items-center gap-1.5 text-xs text-muted">
                            <span className="size-1.5 animate-pulse rounded-full bg-celadon" />
                            <span>{msg.pendingLabel || "正在组织回复…"}</span>
                          </span>
                        )}
                      </div>
                    </motion.div>
                  ))}

                  {/* 用户发出的图片 / 短视频精致缩略卡片 */}
                  {isUser && msg.attachments && msg.attachments.length > 0 && (
                    <div className="flex flex-wrap justify-end gap-2">
                      {msg.attachments.map(att => (
                        <div
                          key={att.id}
                          className="glass-bubble relative overflow-hidden rounded-2xl p-1.5"
                        >
                          {att.kind === "image" && att.previewUrl ? (
                            <img
                              src={att.previewUrl}
                              alt={att.filename}
                              className="h-32 max-w-[220px] rounded-xl object-cover"
                            />
                          ) : (
                            <div className="flex items-center gap-2.5 rounded-xl bg-island/90 px-3.5 py-2.5 text-xs text-white">
                              <span className="flex size-7 items-center justify-center rounded-full bg-apricot/25 text-apricot">
                                <Film className="size-3.5" />
                              </span>
                              <div className="min-w-0">
                                <p className="max-w-[160px] truncate font-medium">{att.filename}</p>
                                <p className="text-[10px] text-white/65">
                                  {att.kind === "video" ? "短视频附件" : "图片附件"} · {Math.max(1, Math.round(att.size / 1024))} KB
                                </p>
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* 方案 E 招牌多色感官脚标胶囊（默认收起，可点击核验真实结果） */}
                  {!isUser && traceItems.length > 0 && (
                    <div className="mt-0.5 max-w-[84%]">
                      <button
                        type="button"
                        aria-expanded={traceOpen}
                        onClick={() => setOpenTraceIds(prev => ({ ...prev, [msg.id]: !prev[msg.id] }))}
                        className="pressable glass-bubble inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-[11.5px] text-muted hover:text-ink"
                      >
                        <span className="flex items-center gap-1">
                          {Array.from(new Set(traceItems.map(i => i.color))).map(color => (
                            <span
                              key={color}
                              className="size-2 rounded-full"
                              style={{ backgroundColor: color }}
                            />
                          ))}
                        </span>
                        <span>
                          已调用 · {Array.from(new Set(traceItems.map(i => i.label))).join(" · ")}
                        </span>
                        <ChevronRight
                          className={`size-3 text-faint transition-transform duration-200 ${
                            traceOpen ? "rotate-90" : ""
                          }`}
                        />
                      </button>

                      <AnimatePresence initial={false}>
                        {traceOpen && (
                          <motion.div
                            initial={{ opacity: 0, y: -4 }}
                            animate={{ opacity: 1, y: 0 }}
                            exit={{ opacity: 0, y: -4 }}
                            transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                            className="glass-bubble mt-2 space-y-1.5 rounded-2xl px-3.5 py-2.5 text-xs"
                          >
                            {traceItems.map((it, idx) => (
                              <div key={idx} className="flex items-start justify-between gap-3">
                                <span className="flex items-center gap-1.5 text-ink">
                                  <span
                                    className="mt-1 size-1.5 shrink-0 rounded-full"
                                    style={{ backgroundColor: it.color }}
                                  />
                                  <span>{it.detail}</span>
                                </span>
                                <span className="shrink-0 text-[10px] text-faint">{it.label}</span>
                              </div>
                            ))}
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                  )}

                  {/* 独立消息底部极轻操作栏：不与多气泡重叠，支持键盘焦点与触屏常显 */}
                  {fullText && (
                    <div
                      className={`flex items-center gap-1 px-1 transition-opacity duration-150 ${
                        isCopied
                          ? "pointer-events-auto opacity-100"
                          : "pointer-events-none opacity-0 group-hover/msg:pointer-events-auto group-hover/msg:opacity-100 group-focus-within/msg:pointer-events-auto group-focus-within/msg:opacity-100 [@media(hover:none)]:pointer-events-auto [@media(hover:none)]:opacity-75"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => void handleCopyMessage(msg.id, fullText)}
                        className={`pressable inline-flex items-center gap-1 rounded-full bg-white/85 px-2 py-1 text-[11px] shadow-xs ${
                          isCopied ? "text-celadon-deep" : "text-faint hover:text-ink"
                        }`}
                        title={isCopied ? "已复制" : "复制"}
                        aria-label={isCopied ? "已复制消息" : "复制消息"}
                      >
                        {isCopied ? <Check className="size-3" /> : <Copy className="size-3" />}
                        {isCopied && <span>已复制</span>}
                      </button>
                      {!demo && typeof msg.seq === "number" && (
                        <button
                          type="button"
                          onClick={() => onDeleteMessage(msg.seq!)}
                          className="pressable rounded-full bg-white/85 p-1.5 text-faint shadow-xs hover:text-lotus-deep"
                          title="删除"
                          aria-label="删除消息"
                        >
                          <Trash2 className="size-3" />
                        </button>
                      )}
                    </div>
                  )}
                </motion.div>
              );
            })
          )}
        </div>
      </div>

      {/* 底部悬浮液态玻璃胶囊输入栏 */}
      <div className="pointer-events-none fixed inset-x-0 bottom-[calc(76px+env(safe-area-inset-bottom))] z-20 px-4 sm:px-8 md:bottom-6 md:pl-24">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, delay: 0.14, ease: [0.23, 1, 0.32, 1] }}
          className="pointer-events-auto mx-auto w-full max-w-[720px]"
        >
          {/* 向上滚动时浮现的轻盈「回到底部」胶囊 */}
          <AnimatePresence>
            {showScrollBottom && messages.length > 0 && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 6 }}
                transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                className="mb-2.5 flex justify-center"
              >
                <button
                  type="button"
                  onClick={scrollToBottom}
                  aria-label="回到底部"
                  className="pressable glass-pill inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium text-ink hover:border-celadon/40 hover:text-celadon-deep"
                >
                  <ArrowDown className="size-3.5 text-celadon" />
                  <span>回到底部</span>
                </button>
              </motion.div>
            )}
          </AnimatePresence>

          {/* 待发送附件预览条 */}
          <AnimatePresence>
            {attachments.length > 0 && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 6 }}
                transition={{ duration: 0.18 }}
                className="mb-2 flex flex-wrap gap-2 px-2"
              >
                {attachments.map(att => (
                  <span
                    key={att.id}
                    className="glass-pill inline-flex items-center gap-2 rounded-full py-1 pr-2 pl-2.5 text-xs text-ink"
                  >
                    {att.kind === "video" ? (
                      <Film className="size-3.5 text-apricot-deep" />
                    ) : (
                      <ImageIcon className="size-3.5 text-celadon" />
                    )}
                    <span className="max-w-[150px] truncate">{att.filename}</span>
                    <button
                      type="button"
                      onClick={() => onRemoveAttachment(att.id)}
                      aria-label={`移除附件 ${att.filename}`}
                      className="pressable rounded-full p-0.5 text-faint hover:text-lotus-deep"
                    >
                      <X className="size-3" />
                    </button>
                  </span>
                ))}
              </motion.div>
            )}
          </AnimatePresence>

          <form
            onSubmit={e => { e.preventDefault(); submit(); }}
            className={`glass-pill flex items-end gap-2 rounded-[28px] px-3 py-2 transition-shadow duration-200 focus-within:ring-2 focus-within:ring-celadon/35 ${
              dragging ? "ring-2 ring-celadon/60" : ""
            }`}
          >
            <div className="flex items-center gap-0.5 pb-1">
              <input
                ref={fileRef}
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm,video/quicktime,.mkv"
                className="hidden"
                onChange={e => {
                  const files = Array.from(e.target.files || []);
                  e.target.value = "";
                  for (const f of files) {
                    onUploadFile(f);
                  }
                }}
              />
              <button
                type="button"
                disabled={demo}
                onClick={() => fileRef.current?.click()}
                aria-label="上传图片或短视频"
                className="pressable flex size-9 items-center justify-center rounded-full text-muted hover:bg-celadon-soft/70 hover:text-celadon-deep disabled:opacity-40"
                title="上传图片或短视频（支持多选、拖拽与粘贴截图）"
              >
                <Paperclip className="size-[18px]" />
              </button>
              <button
                type="button"
                disabled={demo}
                onClick={onRequestLocation}
                aria-label={clientLocation ? "已授权大致位置" : "按需授权位置"}
                className={`pressable flex size-9 items-center justify-center rounded-full disabled:opacity-40 ${
                  clientLocation
                    ? "bg-celadon-soft text-celadon-deep"
                    : "text-muted hover:bg-celadon-soft/70 hover:text-celadon-deep"
                }`}
                title={
                  clientLocation
                    ? "已按需授权大致位置（仅驻留内存，500m 模糊保护隐私）"
                    : "按需授权位置（用于查天气/附近真实地点）"
                }
              >
                <MapPin className="size-[18px]" />
              </button>
              <button
                type="button"
                disabled={demo || messages.length === 0}
                onClick={onOpenFeedback}
                aria-label="记录反馈留证"
                className="pressable hidden size-9 items-center justify-center rounded-full text-faint hover:bg-apricot-soft hover:text-apricot-deep disabled:opacity-35 sm:flex"
                title="记录反馈留证"
              >
                <MessageSquareWarning className="size-[17px]" />
              </button>
            </div>

            <textarea
              ref={textareaRef}
              rows={1}
              value={draft}
              disabled={demo}
              onChange={e => { onDraftChange(e.target.value); autoResize(e.target); }}
              onPaste={handlePaste}
              onKeyDown={e => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  submit();
                }
              }}
              placeholder={
                demo
                  ? "只读演示模式 · 点顶部灵动岛配置模型后即可开始真实对话"
                  : dragging
                  ? "松开即可附加图片或短视频…"
                  : "输入消息，或粘贴截图、贴视频链接、拖入短视频…"
              }
              className="max-h-36 min-h-[40px] flex-1 resize-none bg-transparent py-2 text-[14px] leading-6 text-ink placeholder:text-faint"
            />

            <div className="pb-1">
              {sending ? (
                <button
                  type="button"
                  onClick={onStop}
                  aria-label="停止回复"
                  className="pressable flex size-9 items-center justify-center rounded-full bg-island text-white shadow-sm hover:bg-island/85"
                >
                  <Square className="size-3.5 fill-current" />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={demo || (!draft.trim() && !attachments.length)}
                  aria-label="发送消息"
                  className="pressable flex size-9 items-center justify-center rounded-full bg-gradient-to-br from-celadon to-celadon-light text-white shadow-[0_6px_16px_-4px_rgba(61,143,125,0.55)] hover:brightness-105 disabled:opacity-40"
                >
                  <ArrowUp className="size-[18px]" strokeWidth={2.2} />
                </button>
              )}
            </div>
          </form>
        </motion.div>
      </div>
    </div>
  );
}

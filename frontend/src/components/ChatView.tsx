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
  Paperclip,
  Square,
  Trash2,
  X,
} from "lucide-react";
import type { ClientLocation, MediaAttachment } from "@/lib/api";
import {
  STARTER_PROMPTS,
  formatChatTimestamp,
  shouldShowTimeDivider,
  timeOfDayGreeting,
  toolDoneLabel,
} from "@/lib/labels";

export interface DisplayMessage {
  id: string;
  seq?: number;
  ts?: number;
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
  keyboardOpen?: boolean;
  avatarSrc: string;
  kernelName: string;
  greeting?: string;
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
  onOpenProfile: () => void;
  onCopy: (text: string) => Promise<boolean> | boolean;
}

function dotColorForTrace(name: string): string {
  if (name.includes("weather") || name.includes("location") || name.includes("place")) return "#56aa96";
  if (name.includes("video") || name.includes("image")) return "#e5954a";
  if (name.includes("world") || name.includes("memory")) return "#a586c4";
  return "#d98594";
}

export function ChatView({
  messages,
  sending,
  demo,
  keyboardOpen = false,
  avatarSrc,
  kernelName,
  greeting,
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
  onOpenProfile,
  onCopy,
}: ChatViewProps) {
  const [dragging, setDragging] = useState(false);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [activeMsgId, setActiveMsgId] = useState<string | null>(null);
  const [openTraceIds, setOpenTraceIds] = useState<Record<string, boolean>>({});

  const scrollRef = useRef<HTMLDivElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const nearBottomRef = useRef(true);
  const forceScrollRef = useRef(true);
  const initialMountRef = useRef(true);
  const dragDepthRef = useRef(0);
  const copyTimerRef = useRef<number | null>(null);

  const displayName = kernelName || "旧识";
  const initialChar = displayName.slice(0, 1);
  const emptyGreeting = (greeting || "").trim() || timeOfDayGreeting(displayName);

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

  useEffect(() => {
    const el = scrollRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    let prevHeight = el.clientHeight;
    const ro = new ResizeObserver(() => {
      const nextHeight = el.clientHeight;
      // 软键盘弹出导致对话可视区变矮时，立即保持贴底，绝不让键盘遮住最新气泡
      if (nextHeight < prevHeight && nearBottomRef.current) {
        el.scrollTop = el.scrollHeight;
      }
      prevHeight = nextHeight;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!keyboardOpen || !nearBottomRef.current) return;
    const el = scrollRef.current;
    if (!el) return;
    const raf = window.requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
    });
    return () => window.cancelAnimationFrame(raf);
  }, [keyboardOpen]);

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
    el.style.height = `${Math.min(el.scrollHeight, 144)}px`;
  }

  function submitText(text: string) {
    if ((!text.trim() && !attachments.length) || sending || demo) return;
    nearBottomRef.current = true;
    forceScrollRef.current = true;
    setShowScrollBottom(false);
    onSend(text);
  }

  function submit() {
    if ((!draft.trim() && !attachments.length) || sending || demo) return;
    const text = draft;
    onDraftChange("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    submitText(text);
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
      {/* 微信式单时间线主滚动区：真实 Flex 弹性区，严格位于输入栏上方，永不被输入栏或软键盘遮挡 */}
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        onClick={() => setActiveMsgId(null)}
        className="touch-scroll min-h-0 flex-1 overflow-y-auto px-3.5 pt-[calc(4.75rem+env(safe-area-inset-top))] pb-4 sm:px-6 md:px-8 md:pt-20 md:pb-6 md:pl-24"
        role="log"
        aria-label="聊天记录"
      >
        <div className="mx-auto flex w-full max-w-[740px] flex-col gap-5">
          {messages.length === 0 ? (
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: [0.23, 1, 0.32, 1] }}
              className="flex min-h-[56vh] flex-col items-center justify-center px-4 text-center"
            >
              {/* 72px 暖玉光晕头像 */}
              <button
                type="button"
                onClick={onOpenProfile}
                title={`看看${displayName}的档案`}
                aria-label={`查看${displayName}的档案`}
                className="pressable group relative mb-5 flex size-[72px] items-center justify-center rounded-full"
              >
                <span
                  aria-hidden="true"
                  className="absolute -inset-2 rounded-full opacity-75 blur-md transition-opacity duration-300 group-hover:opacity-100"
                  style={{
                    background:
                      "radial-gradient(circle, rgba(246,206,155,0.55) 0%, rgba(162,214,200,0.42) 58%, transparent 75%)",
                  }}
                />
                <span className="relative flex size-[72px] items-center justify-center overflow-hidden rounded-full border-2 border-white/95 bg-gradient-to-br from-celadon-soft via-[#fffdf9] to-apricot-soft shadow-[0_12px_28px_-10px_rgba(46,115,100,0.28)]">
                  {avatarSrc ? (
                    <img src={avatarSrc} alt={displayName} className="h-full w-full object-cover" />
                  ) : (
                    <span className="font-serif text-[28px] text-celadon-deep">{initialChar}</span>
                  )}
                </span>
              </button>

              <h2 className="font-serif text-2xl tracking-[0.1em] text-ink">
                {displayName}
              </h2>

              <p className="mt-3 max-w-md text-[13.5px] leading-7 text-muted">
                {emptyGreeting}
              </p>

              {/* 3 个暖玉轻话题胶囊：轻点即聊 */}
              <div className="mt-7 flex flex-wrap items-center justify-center gap-2.5">
                {STARTER_PROMPTS.map(prompt => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={demo || sending}
                    onClick={() => submitText(prompt)}
                    className="pressable glass-bubble rounded-full px-4 py-2 text-xs text-ink/85 hover:border-celadon/40 hover:text-celadon-deep disabled:opacity-45"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </motion.div>
          ) : (
            messages.map((msg, msgIdx) => {
              const prevMsg = msgIdx > 0 ? messages[msgIdx - 1] : undefined;
              const showDivider = shouldShowTimeDivider(prevMsg?.ts, msg.ts);
              const isUser = msg.role === "user";
              const fullText = msg.bubbles.filter(b => b.trim()).join("\n\n");
              const isCopied = copiedId === msg.id;
              const isActionActive = activeMsgId === msg.id;

              const traceItems: Array<{ key: string; label: string; detail: string; color: string }> = [];
              for (const r of msg.recalled || []) {
                traceItems.push({
                  key: "world",
                  label: toolDoneLabel("world", r.subject),
                  detail: `${r.subject ? `${r.subject}：` : ""}${r.text || ""}`,
                  color: dotColorForTrace("world"),
                });
              }
              for (const t of msg.tools || []) {
                traceItems.push({
                  key: t.name,
                  label: toolDoneLabel(t.name, undefined, t.summary),
                  detail: t.summary || (t.ok ? "看过了" : "没查到"),
                  color: dotColorForTrace(t.name),
                });
              }
              const traceOpen = Boolean(openTraceIds[msg.id]);
              const uniqueTraceLabels = Array.from(new Set(traceItems.map(i => i.label)));
              const uniqueTraceColors = Array.from(new Set(traceItems.map(i => i.color)));

              return (
                <div key={msg.id} className="flex flex-col gap-3">
                  {/* 微信式暖灰磨砂时间分隔线 */}
                  {showDivider && msg.ts && (
                    <div className="my-1 flex justify-center">
                      <span className="rounded-full bg-[#efe8dc]/70 px-3 py-0.5 text-[11px] tracking-wide text-faint/90 backdrop-blur-xs">
                        {formatChatTimestamp(msg.ts)}
                      </span>
                    </div>
                  )}

                  <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
                    className={`group/msg flex flex-col gap-2 ${isUser ? "items-end" : "items-start"}`}
                  >
                    {/* 气泡列表：助手首气泡带 34px 圆形头像，连续气泡对齐缩进不重复头像 */}
                    {msg.bubbles.map((text, bIdx) => (
                      <motion.div
                        key={`${msg.id}-${bIdx}`}
                        initial={bIdx > 0 ? { opacity: 0, y: 8 } : false}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.26, ease: [0.23, 1, 0.32, 1] }}
                        className={
                          isUser
                            ? "flex max-w-[85%] justify-end sm:max-w-[78%]"
                            : "flex w-full max-w-[92%] items-start gap-2.5 sm:max-w-[82%]"
                        }
                      >
                        {!isUser && (
                          bIdx === 0 ? (
                            <button
                              type="button"
                              onClick={e => {
                                e.stopPropagation();
                                onOpenProfile();
                              }}
                              title={`查看${displayName}的档案`}
                              aria-label={`查看${displayName}的档案`}
                              className="pressable mt-0.5 flex size-[30px] shrink-0 items-center justify-center overflow-hidden rounded-full border border-white/95 bg-gradient-to-br from-celadon-soft via-[#fffdf9] to-apricot-soft shadow-[0_6px_16px_-6px_rgba(46,115,100,0.3)] sm:size-[34px]"
                            >
                              {avatarSrc ? (
                                <img src={avatarSrc} alt={displayName} className="h-full w-full object-cover" />
                              ) : (
                                <span className="font-serif text-[13px] text-celadon-deep sm:text-[14px]">{initialChar}</span>
                              )}
                            </button>
                          ) : (
                            <span className="w-[30px] shrink-0 sm:w-[34px]" aria-hidden="true" />
                          )
                        )}

                        <div
                          onClick={e => {
                            e.stopPropagation();
                            if (!fullText) return;
                            if (typeof window !== "undefined" && window.getSelection()?.toString()) return;
                            setActiveMsgId(curr => (curr === msg.id ? null : msg.id));
                          }}
                          className={
                            isUser
                              ? "celadon-bubble rounded-[22px] rounded-br-[8px] px-4 py-2.5 text-[14.5px] leading-relaxed sm:px-4.5 sm:py-3"
                              : "glass-bubble rounded-[22px] rounded-tl-[8px] px-4 py-2.5 text-[14.5px] leading-[1.85] text-ink sm:px-4.5 sm:py-3"
                          }
                        >
                          <div className="whitespace-pre-wrap break-words">
                            {text || (
                              <span className="inline-flex items-center gap-1.5 text-xs text-muted">
                                <span className="size-1.5 animate-pulse rounded-full bg-celadon" />
                                <span>{msg.pendingLabel || "正在打字…"}</span>
                              </span>
                            )}
                          </div>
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
                                    {att.kind === "video" ? "短视频" : "图片"} · {Math.max(1, Math.round(att.size / 1024))} KB
                                  </p>
                                </div>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    {/* 决策 2：极轻自然脚注（迷你彩色圆点 + 极淡一行人话，平时不抢戏，轻点展开核验） */}
                    {!isUser && traceItems.length > 0 && (
                      <div className="max-w-[90%] pl-[40px] sm:max-w-[88%] sm:pl-[44px]">
                        <button
                          type="button"
                          aria-expanded={traceOpen}
                          onClick={e => {
                            e.stopPropagation();
                            setOpenTraceIds(prev => ({ ...prev, [msg.id]: !prev[msg.id] }));
                          }}
                          className="pressable inline-flex items-center gap-1.5 rounded-full py-0.5 text-[11px] text-faint/80 hover:text-muted"
                        >
                          <span className="flex items-center gap-1">
                            {uniqueTraceColors.map(color => (
                              <span
                                key={color}
                                className="size-1.5 rounded-full opacity-85"
                                style={{ backgroundColor: color }}
                              />
                            ))}
                          </span>
                          <span>{uniqueTraceLabels.join(" · ")}</span>
                          <ChevronRight
                            className={`size-2.5 opacity-60 transition-transform duration-200 ${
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
                              className="glass-bubble mt-1.5 space-y-1.5 rounded-2xl px-3.5 py-2.5 text-xs"
                            >
                              {traceItems.map((it, idx) => (
                                <div key={idx} className="flex items-start justify-between gap-3">
                                  <span className="flex items-start gap-1.5 text-ink">
                                    <span
                                      className="mt-1.5 size-1.5 shrink-0 rounded-full"
                                      style={{ backgroundColor: it.color }}
                                    />
                                    <span className="leading-5">{it.detail}</span>
                                  </span>
                                  <span className="shrink-0 text-[10px] text-faint">{it.label}</span>
                                </div>
                              ))}
                            </motion.div>
                          )}
                        </AnimatePresence>
                      </div>
                    )}

                    {/* 极轻操作行：桌面端 hover 显现，移动端轻点气泡呼出「复制 / 删掉」 */}
                    {fullText && (
                      <div
                        className={`flex items-center gap-1.5 transition-opacity duration-150 ${
                          isUser ? "px-1" : "pl-[40px] sm:pl-[44px]"
                        } ${
                          isCopied
                            ? "pointer-events-auto opacity-100"
                            : isActionActive
                            ? "pointer-events-auto opacity-100 md:pointer-events-none md:opacity-0 md:group-hover/msg:pointer-events-auto md:group-hover/msg:opacity-100 md:group-focus-within/msg:pointer-events-auto md:group-focus-within/msg:opacity-100"
                            : "pointer-events-none opacity-0 md:group-hover/msg:pointer-events-auto md:group-hover/msg:opacity-100 md:group-focus-within/msg:pointer-events-auto md:group-focus-within/msg:opacity-100"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={e => {
                            e.stopPropagation();
                            void handleCopyMessage(msg.id, fullText);
                          }}
                          className={`pressable inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1.5 text-[11px] shadow-xs md:bg-white/85 md:px-2 md:py-1 ${
                            isCopied ? "text-celadon-deep" : "text-faint hover:text-ink"
                          }`}
                          title={isCopied ? "已复制" : "复制"}
                          aria-label={isCopied ? "已复制消息" : "复制消息"}
                        >
                          {isCopied ? <Check className="size-3" /> : <Copy className="size-3" />}
                          {isCopied ? <span>已复制</span> : <span className="md:hidden">复制</span>}
                        </button>
                        {!demo && typeof msg.seq === "number" && (
                          <button
                            type="button"
                            onClick={e => {
                              e.stopPropagation();
                              setActiveMsgId(null);
                              onDeleteMessage(msg.seq!);
                            }}
                            className="pressable inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1.5 text-[11px] text-faint shadow-xs hover:text-lotus-deep md:bg-white/85 md:p-1.5"
                            title="删掉"
                            aria-label="删掉这条消息"
                          >
                            <Trash2 className="size-3" />
                            <span className="md:hidden">删掉</span>
                          </button>
                        )}
                      </div>
                    )}
                  </motion.div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* 底部液态玻璃胶囊输入栏：纳入 Flex 底部槽位，弹软键盘时与对话区同步收缩，彻底告别遮挡 */}
      <div
        className={`relative z-20 shrink-0 px-3.5 pt-2 transition-[padding] duration-200 ease-out sm:px-6 md:px-8 md:pb-6 md:pl-24 ${
          keyboardOpen ? "pb-2.5" : "pb-[calc(76px+env(safe-area-inset-bottom))]"
        }`}
      >
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, delay: 0.14, ease: [0.23, 1, 0.32, 1] }}
          className="relative mx-auto w-full max-w-[720px]"
        >
          {/* 向上滚动时浮现的轻盈「回到底部」胶囊 */}
          <AnimatePresence>
            {showScrollBottom && messages.length > 0 && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 6 }}
                transition={{ duration: 0.18, ease: [0.23, 1, 0.32, 1] }}
                className="pointer-events-none absolute inset-x-0 -top-11 flex justify-center"
              >
                <button
                  type="button"
                  onClick={scrollToBottom}
                  aria-label="回到底部"
                  className="pointer-events-auto pressable glass-pill inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium text-ink hover:border-celadon/40 hover:text-celadon-deep"
                >
                  <ArrowDown className="size-3.5 text-celadon" />
                  <span>回到最新消息</span>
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
                aria-label="发张照片或短视频给她"
                className="pressable flex size-9 items-center justify-center rounded-full text-muted hover:bg-celadon-soft/70 hover:text-celadon-deep disabled:opacity-40"
                title="发张照片或短视频给她（也支持拖拽和粘贴）"
              >
                <Paperclip className="size-[18px]" />
              </button>
              <button
                type="button"
                disabled={demo}
                onClick={onRequestLocation}
                aria-label={clientLocation ? "已告诉她你大概在哪" : "告诉她你在哪"}
                className={`pressable flex size-9 items-center justify-center rounded-full disabled:opacity-40 ${
                  clientLocation
                    ? "bg-celadon-soft text-celadon-deep"
                    : "text-muted hover:bg-celadon-soft/70 hover:text-celadon-deep"
                }`}
                title={
                  clientLocation
                    ? "已告诉她你大概在哪（仅本次会话有效）"
                    : "告诉她你在哪"
                }
              >
                <MapPin className="size-[18px]" />
              </button>
            </div>

            <textarea
              ref={textareaRef}
              rows={1}
              value={draft}
              disabled={demo}
              enterKeyHint="send"
              onFocus={() => {
                if (nearBottomRef.current && scrollRef.current) {
                  window.setTimeout(() => {
                    if (scrollRef.current && nearBottomRef.current) {
                      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
                    }
                  }, 180);
                }
              }}
              onChange={e => { onDraftChange(e.target.value); autoResize(e.target); }}
              onPaste={handlePaste}
              onKeyDown={e => {
                const isCoarsePointer =
                  typeof window !== "undefined" &&
                  Boolean(window.matchMedia?.("(pointer: coarse)").matches);
                if (isCoarsePointer) return;
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  submit();
                }
              }}
              placeholder={
                demo
                  ? "演示模式 · 点顶部灵动岛里的设置填好模型就可以开聊"
                  : dragging
                  ? "松开就可以发给她看…"
                  : `和${displayName}说点什么…`
              }
              className="max-h-36 min-h-[40px] flex-1 resize-none bg-transparent py-2 text-[14px] leading-6 text-ink placeholder:text-faint"
            />

            <div className="pb-1">
              {sending ? (
                <button
                  type="button"
                  onClick={onStop}
                  aria-label="停一下"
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

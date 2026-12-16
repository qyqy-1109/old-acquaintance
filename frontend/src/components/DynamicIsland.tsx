import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  CloudSun,
  Compass,
  Film,
  Search,
  Settings,
  Sparkles,
  Sun,
  Volume2,
  VolumeX,
} from "lucide-react";

export interface IslandStatus {
  mode: "idle" | "working" | "done" | "error";
  label: string;
  tool?: string;
}

interface DynamicIslandProps {
  kernelName: string;
  avatarSrc?: string;
  status: IslandStatus;
  ttsEnabled: boolean;
  onToggleTts: () => void;
  onOpenSearch: () => void;
  onOpenSettings: () => void;
  onReplaySplash: () => void;
}

function accentForTool(tool?: string): { dot: string; glow: string; Icon: typeof Sparkles } {
  if (!tool) return { dot: "#56aa96", glow: "rgba(86,170,150,0.65)", Icon: Sparkles };
  if (tool.includes("weather")) return { dot: "#67c2ad", glow: "rgba(103,194,173,0.7)", Icon: CloudSun };
  if (tool.includes("place") || tool.includes("location")) return { dot: "#5ab3a0", glow: "rgba(90,179,160,0.7)", Icon: Compass };
  if (tool.includes("video") || tool.includes("image")) return { dot: "#e8a054", glow: "rgba(232,160,84,0.75)", Icon: Film };
  if (tool.includes("memory") || tool.includes("world")) return { dot: "#bc9be0", glow: "rgba(188,155,224,0.7)", Icon: Sparkles };
  return { dot: "#e5954a", glow: "rgba(229,149,74,0.7)", Icon: Sparkles };
}

const ISLAND_SPRING = {
  type: "spring" as const,
  stiffness: 360,
  damping: 30,
  mass: 0.78,
};

export function DynamicIsland({
  kernelName,
  avatarSrc = "",
  status,
  ttsEnabled,
  onToggleTts,
  onOpenSearch,
  onOpenSettings,
  onReplaySplash,
}: DynamicIslandProps) {
  const [expanded, setExpanded] = useState(false);
  const [trayWidth, setTrayWidth] = useState(148);

  const islandRef = useRef<HTMLDivElement | null>(null);
  const trayInnerRef = useRef<HTMLDivElement | null>(null);
  const leaveTimerRef = useRef<number | null>(null);

  const isWorking = status.mode === "working";
  const showStatus = status.mode !== "idle";
  const canExpand = !isWorking;
  const isExpanded = expanded && canExpand;
  const accent = accentForTool(status.tool);
  const StatusIcon = accent.Icon;
  const displayName = kernelName || "旧识";
  const initialChar = displayName.slice(0, 1);

  useEffect(() => {
    if (isWorking) setExpanded(false);
  }, [isWorking]);

  useEffect(() => {
    return () => {
      if (leaveTimerRef.current) window.clearTimeout(leaveTimerRef.current);
    };
  }, []);

  // 测量内托盘自然宽度，只驱动内托盘从 0 <-> trayWidth 单一弹簧伸缩（外胶囊自然贴合，收起时严格 0px 绝不留黑条）
  useLayoutEffect(() => {
    const measure = () => {
      if (trayInnerRef.current) {
        const w = Math.ceil(trayInnerRef.current.scrollWidth);
        if (w > 0) setTrayWidth(w);
      }
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    if (trayInnerRef.current) ro.observe(trayInnerRef.current);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!isExpanded) return;
    const onPointerDown = (e: PointerEvent) => {
      if (islandRef.current && !islandRef.current.contains(e.target as Node)) {
        setExpanded(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExpanded(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isExpanded]);

  function handleMouseEnter() {
    if (leaveTimerRef.current) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
  }

  function handleMouseLeave() {
    if (!isExpanded) return;
    if (typeof window !== "undefined" && !window.matchMedia?.("(hover: hover)").matches) {
      return;
    }
    if (leaveTimerRef.current) window.clearTimeout(leaveTimerRef.current);
    leaveTimerRef.current = window.setTimeout(() => {
      setExpanded(false);
    }, 260);
  }

  const actions = [
    {
      key: "search",
      label: "翻聊天记录",
      title: "翻聊天记录（Ctrl/Cmd+K）",
      onClick: () => { setExpanded(false); onOpenSearch(); },
      icon: <Search className="size-3.5" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "tts",
      label: ttsEnabled ? "关闭她的声音" : "开启她的声音",
      title: ttsEnabled ? "她的声音：已开启" : "她的声音：已静音",
      onClick: onToggleTts,
      icon: ttsEnabled ? <Volume2 className="size-3.5 text-[#67c2ad]" /> : <VolumeX className="size-3.5" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "splash",
      label: "重温推窗",
      title: "重温推窗",
      onClick: () => { setExpanded(false); onReplaySplash(); },
      icon: <Sun className="size-3.5 text-[#f2c078]" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "settings",
      label: "设置",
      title: "设置",
      onClick: () => { setExpanded(false); onOpenSettings(); },
      icon: <Settings className="size-3.5 text-white/80" />,
      hoverClass: "hover:text-white",
    },
  ];

  const dotColor = status.mode === "error" ? "#e07b88" : accent.dot;
  const dotGlow = status.mode === "error" ? "rgba(224,123,136,0.7)" : accent.glow;

  return (
    <div className="pointer-events-none fixed inset-x-0 top-[calc(0.75rem+env(safe-area-inset-top))] z-30 flex justify-center px-3 md:top-4 md:px-4">
      <div
        ref={islandRef}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        className="dynamic-island pointer-events-auto flex h-10 max-w-[calc(100vw-1.5rem)] items-center overflow-hidden rounded-full px-3 text-xs text-[#f6f3ec]"
      >
        <button
          type="button"
          disabled={isWorking}
          aria-expanded={isExpanded}
          aria-label={isExpanded ? "收起快捷操作" : "展开快捷操作"}
          onClick={() => {
            if (!isWorking) setExpanded(v => !v);
          }}
          className="pressable flex shrink-0 items-center gap-2.5 text-left disabled:cursor-default"
          title={isWorking ? status.label : isExpanded ? "收起快捷操作" : "展开快捷操作"}
        >
          {/* 22px 她的圆形头像 + 右下角 7px 在线呼吸光点 */}
          <span className="relative flex size-[22px] shrink-0 items-center justify-center">
            <span className="flex size-[22px] items-center justify-center overflow-hidden rounded-full border border-white/20 bg-gradient-to-br from-[#56aa96]/90 to-[#e5954a]/85 text-[10.5px] font-medium text-[#fffdf9]">
              {avatarSrc ? (
                <img src={avatarSrc} alt={displayName} className="h-full w-full object-cover" />
              ) : (
                <span className="font-serif leading-none">{initialChar}</span>
              )}
            </span>

            <span className="absolute -right-0.5 -bottom-0.5 flex size-[7px] items-center justify-center">
              {isWorking ? (
                <motion.span
                  className="absolute inset-[-2px] rounded-full"
                  style={{ backgroundColor: dotColor }}
                  animate={{ scale: [1, 1.85, 1], opacity: [0.78, 0, 0.78] }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
                />
              ) : (
                <motion.span
                  className="absolute inset-[-1px] rounded-full"
                  style={{ backgroundColor: dotColor }}
                  animate={{ opacity: [0.35, 0.75, 0.35] }}
                  transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }}
                />
              )}
              <span
                className="relative size-[7px] rounded-full ring-[1.5px] ring-[#1c2421] transition-colors duration-200"
                style={{
                  backgroundColor: dotColor,
                  boxShadow: `0 0 8px ${dotGlow}`,
                }}
              />
            </span>
          </span>

          <AnimatePresence mode="wait" initial={false}>
            {showStatus ? (
              <motion.span
                key={status.label}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
                className="flex max-w-[168px] items-center gap-1.5 whitespace-nowrap font-medium tracking-wide sm:max-w-[220px]"
              >
                {status.tool && <StatusIcon className="size-3.5 shrink-0" style={{ color: dotColor }} />}
                <span className="truncate">{status.label}</span>
              </motion.span>
            ) : (
              <motion.span
                key="idle"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="whitespace-nowrap pr-0.5 font-medium tracking-wider text-[#f3efe6]"
              >
                {displayName}
              </motion.span>
            )}
          </AnimatePresence>
        </button>

        {/* 单一弹簧伸缩槽：收起严格 0px（零留白），展开平滑撑开到精确 trayWidth */}
        <motion.div
          aria-hidden={!isExpanded}
          initial={false}
          animate={{ width: isExpanded ? trayWidth : 0 }}
          transition={ISLAND_SPRING}
          style={{ willChange: "width" }}
          className={`overflow-hidden ${isExpanded ? "pointer-events-auto" : "pointer-events-none"}`}
        >
          <motion.div
            ref={trayInnerRef}
            initial={false}
            animate={{
              opacity: isExpanded ? 1 : 0,
              x: isExpanded ? 0 : -8,
              scale: isExpanded ? 1 : 0.95,
            }}
            transition={
              isExpanded
                ? { duration: 0.22, delay: 0.03, ease: [0.23, 1, 0.32, 1] }
                : { duration: 0.11, ease: "easeOut" }
            }
            style={{ willChange: "transform, opacity" }}
            className="flex w-max items-center pl-2.5"
          >
            <span className="mr-2 h-3.5 w-px shrink-0 bg-white/15" aria-hidden="true" />
            <div className="flex items-center gap-1">
              {actions.map((act, idx) => (
                <motion.button
                  key={act.key}
                  type="button"
                  tabIndex={isExpanded ? 0 : -1}
                  onClick={act.onClick}
                  initial={false}
                  animate={{
                    opacity: isExpanded ? 1 : 0,
                    scale: isExpanded ? 1 : 0.88,
                  }}
                  transition={
                    isExpanded
                      ? { duration: 0.18, delay: 0.03 + idx * 0.015, ease: [0.23, 1, 0.32, 1] }
                      : { duration: 0.09, ease: "easeOut" }
                  }
                  className={`pressable flex size-8 items-center justify-center rounded-full text-white/75 hover:bg-white/14 md:size-auto md:p-1.5 ${act.hoverClass}`}
                  title={act.title}
                  aria-label={act.label}
                >
                  {act.icon}
                </motion.button>
              ))}
            </div>
          </motion.div>
        </motion.div>
      </div>
    </div>
  );
}

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  CloudSun,
  Compass,
  Film,
  KeyRound,
  LogOut,
  MessagesSquare,
  Search,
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
  status: IslandStatus;
  ttsEnabled: boolean;
  demo?: boolean;
  onToggleTts: () => void;
  onOpenSearch: () => void;
  onOpenSessions: () => void;
  onOpenSettings: () => void;
  onReplaySplash: () => void;
  onLogout: () => void;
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
  stiffness: 340,
  damping: 30,
  mass: 0.78,
};

// 灵动岛左右内边距（px-3.5 * 2 = 28px）
const PILL_PADDING_X = 28;

export function DynamicIsland({
  kernelName,
  status,
  ttsEnabled,
  demo = false,
  onToggleTts,
  onOpenSearch,
  onOpenSessions,
  onOpenSettings,
  onReplaySplash,
  onLogout,
}: DynamicIslandProps) {
  const [expanded, setExpanded] = useState(false);
  const [triggerWidth, setTriggerWidth] = useState(0);
  const [trayWidth, setTrayWidth] = useState(0);
  const [springReady, setSpringReady] = useState(false);

  const islandRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const trayRef = useRef<HTMLDivElement | null>(null);
  const leaveTimerRef = useRef<number | null>(null);

  const isWorking = status.mode === "working";
  const showStatus = status.mode !== "idle";
  const canExpand = !isWorking;
  const isExpanded = expanded && canExpand;
  const accent = accentForTool(status.tool);
  const StatusIcon = accent.Icon;

  useEffect(() => {
    if (isWorking) setExpanded(false);
  }, [isWorking]);

  useEffect(() => {
    return () => {
      if (leaveTimerRef.current) window.clearTimeout(leaveTimerRef.current);
    };
  }, []);

  // 精确测量触发区与快捷动作托盘的自然宽度，用单一弹簧驱动外胶囊 width（零 layout FLIP 变形、零挂载抖动）
  useLayoutEffect(() => {
    const measure = () => {
      if (triggerRef.current) {
        setTriggerWidth(Math.ceil(triggerRef.current.getBoundingClientRect().width));
      }
      if (trayRef.current) {
        setTrayWidth(Math.ceil(trayRef.current.scrollWidth));
      }
    };
    measure();
    const raf = window.requestAnimationFrame(() => setSpringReady(true));

    if (typeof ResizeObserver === "undefined") {
      return () => window.cancelAnimationFrame(raf);
    }
    const ro = new ResizeObserver(measure);
    if (triggerRef.current) ro.observe(triggerRef.current);
    if (trayRef.current) ro.observe(trayRef.current);
    return () => {
      window.cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [kernelName, status.label, showStatus, demo]);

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
    if (leaveTimerRef.current) window.clearTimeout(leaveTimerRef.current);
    // 260ms 宽容延迟，鼠标偶尔擦过边缘不会生硬秒缩
    leaveTimerRef.current = window.setTimeout(() => {
      setExpanded(false);
    }, 260);
  }

  const logoutLabel = demo ? "退出演示" : "退出登录";
  const measuredTarget = triggerWidth > 0 ? triggerWidth + (isExpanded ? trayWidth : 0) + PILL_PADDING_X : undefined;

  const actions = [
    {
      key: "sessions",
      label: "切换会话",
      title: "切换会话",
      onClick: () => { setExpanded(false); onOpenSessions(); },
      icon: <MessagesSquare className="size-3.5" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "search",
      label: "搜索记忆与对话",
      title: "搜索记忆与对话（Ctrl/Cmd+K）",
      onClick: () => { setExpanded(false); onOpenSearch(); },
      icon: <Search className="size-3.5" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "tts",
      label: ttsEnabled ? "关闭语音朗读" : "开启语音朗读",
      title: ttsEnabled ? "关闭语音朗读" : "开启语音朗读",
      onClick: onToggleTts,
      icon: ttsEnabled ? <Volume2 className="size-3.5 text-[#67c2ad]" /> : <VolumeX className="size-3.5" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "settings",
      label: "模型与视觉/地图设置",
      title: "模型与视觉/地图设置",
      onClick: () => { setExpanded(false); onOpenSettings(); },
      icon: <KeyRound className="size-3.5 text-[#e8a054]" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "splash",
      label: "重放推窗见光开屏",
      title: "重放「推窗见光」开屏",
      onClick: () => { setExpanded(false); onReplaySplash(); },
      icon: <Sun className="size-3.5 text-[#f2c078]" />,
      hoverClass: "hover:text-white",
    },
    {
      key: "logout",
      label: logoutLabel,
      title: logoutLabel,
      onClick: () => { setExpanded(false); onLogout(); },
      icon: <LogOut className="size-3.5" />,
      hoverClass: "hover:text-[#f2a6b3]",
    },
  ];

  return (
    <div className="pointer-events-none fixed inset-x-0 top-4 z-30 flex justify-center px-4">
      <motion.div
        ref={islandRef}
        initial={false}
        animate={measuredTarget ? { width: measuredTarget } : undefined}
        transition={springReady ? ISLAND_SPRING : { duration: 0 }}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        style={{ willChange: "width" }}
        className="dynamic-island pointer-events-auto flex h-10 max-w-[calc(100vw-2rem)] items-center overflow-hidden rounded-full px-3.5 text-xs text-[#f6f3ec]"
      >
        <button
          ref={triggerRef}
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
          {/* 多色呼吸光点 */}
          <span className="relative flex size-2.5 shrink-0 items-center justify-center">
            {isWorking && (
              <motion.span
                className="absolute inset-0 rounded-full"
                style={{ backgroundColor: accent.dot }}
                animate={{ scale: [1, 1.9, 1], opacity: [0.75, 0, 0.75] }}
                transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
              />
            )}
            <span
              className="relative size-2 rounded-full transition-colors duration-200"
              style={{
                backgroundColor: status.mode === "error" ? "#e07b88" : accent.dot,
                boxShadow: `0 0 10px ${status.mode === "error" ? "rgba(224,123,136,0.7)" : accent.glow}`,
              }}
            />
          </span>

          <AnimatePresence mode="wait" initial={false}>
            {showStatus ? (
              <motion.span
                key={status.label}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
                className="flex max-w-[220px] items-center gap-1.5 whitespace-nowrap font-medium tracking-wide"
              >
                <StatusIcon className="size-3.5 shrink-0" style={{ color: accent.dot }} />
                <span className="truncate">{status.label}</span>
              </motion.span>
            ) : (
              <motion.span
                key="idle"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="whitespace-nowrap font-medium tracking-wider text-[#f3efe6]"
              >
                {kernelName || "旧识"}
              </motion.span>
            )}
          </AnimatePresence>
        </button>

        {/* 常驻挂载的快捷动作托盘：零 DOM 挂载卡顿，随外胶囊单一弹簧丝滑显隐 */}
        <motion.div
          ref={trayRef}
          aria-hidden={!isExpanded}
          initial={false}
          animate={{
            opacity: isExpanded ? 1 : 0,
            x: isExpanded ? 0 : -10,
            scale: isExpanded ? 1 : 0.94,
          }}
          transition={
            isExpanded
              ? { duration: 0.24, delay: 0.04, ease: [0.23, 1, 0.32, 1] }
              : { duration: 0.12, ease: [0.23, 1, 0.32, 1] }
          }
          style={{ willChange: "transform, opacity" }}
          className={`flex shrink-0 items-center pl-2.5 ${
            isExpanded ? "pointer-events-auto" : "pointer-events-none"
          }`}
        >
          <span className="mr-2 h-3.5 w-px shrink-0 bg-white/15" aria-hidden="true" />
          <div className="flex items-center gap-1">
            {actions.map((act, idx) => (
              <motion.button
                key={act.key}
                type="button"
                tabIndex={isExpanded ? 0 : -1}
                onClick={act.onClick}
                animate={{
                  opacity: isExpanded ? 1 : 0,
                  scale: isExpanded ? 1 : 0.86,
                }}
                transition={
                  isExpanded
                    ? { duration: 0.2, delay: 0.04 + idx * 0.018, ease: [0.23, 1, 0.32, 1] }
                    : { duration: 0.1, ease: "easeOut" }
                }
                className={`pressable rounded-full p-1.5 text-white/75 hover:bg-white/14 ${act.hoverClass}`}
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
  );
}

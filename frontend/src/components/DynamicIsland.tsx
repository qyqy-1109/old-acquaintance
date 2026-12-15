import { useEffect, useRef, useState } from "react";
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
  const islandRef = useRef<HTMLDivElement | null>(null);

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

  const logoutLabel = demo ? "退出演示" : "退出登录";

  return (
    <div className="pointer-events-none fixed inset-x-0 top-4 z-30 flex justify-center px-4">
      <motion.div
        ref={islandRef}
        layout
        transition={{ type: "spring", duration: 0.38, bounce: 0 }}
        onMouseLeave={() => setExpanded(false)}
        className="dynamic-island pointer-events-auto flex max-w-[calc(100vw-2rem)] items-center gap-2.5 overflow-hidden rounded-full px-3.5 py-2 text-xs text-[#f6f3ec]"
      >
        <button
          type="button"
          disabled={isWorking}
          aria-expanded={isExpanded}
          aria-label={isExpanded ? "收起快捷操作" : "展开快捷操作"}
          onClick={() => {
            if (!isWorking) setExpanded(v => !v);
          }}
          className="pressable flex min-w-0 items-center gap-2.5 text-left disabled:cursor-default"
          title={isWorking ? status.label : "展开快捷操作"}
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
              className="relative size-2 rounded-full"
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
                transition={{ duration: 0.22, ease: [0.23, 1, 0.32, 1] }}
                className="flex min-w-0 items-center gap-1.5 font-medium tracking-wide"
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
                transition={{ duration: 0.2 }}
                className="truncate font-medium tracking-wider text-[#f3efe6]"
              >
                {kernelName || "旧识"}
              </motion.span>
            )}
          </AnimatePresence>
        </button>

        {/* 点击灵动岛展开的极简快捷动作（仅 working 时锁定） */}
        <AnimatePresence initial={false}>
          {isExpanded && (
            <motion.div
              initial={{ opacity: 0, width: 0 }}
              animate={{ opacity: 1, width: "auto" }}
              exit={{ opacity: 0, width: 0 }}
              transition={{ duration: 0.24, ease: [0.23, 1, 0.32, 1] }}
              className="flex shrink-0 items-center gap-1 overflow-hidden border-l border-white/15 pl-2"
            >
              <button
                type="button"
                onClick={() => { setExpanded(false); onOpenSessions(); }}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-white"
                title="切换会话"
                aria-label="切换会话"
              >
                <MessagesSquare className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={() => { setExpanded(false); onOpenSearch(); }}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-white"
                title="搜索记忆与对话（Ctrl/Cmd+K）"
                aria-label="搜索记忆与对话"
              >
                <Search className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={onToggleTts}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-white"
                title={ttsEnabled ? "关闭语音朗读" : "开启语音朗读"}
                aria-label={ttsEnabled ? "关闭语音朗读" : "开启语音朗读"}
              >
                {ttsEnabled ? <Volume2 className="size-3.5 text-[#67c2ad]" /> : <VolumeX className="size-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => { setExpanded(false); onOpenSettings(); }}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-white"
                title="模型与视觉/地图设置"
                aria-label="模型与视觉/地图设置"
              >
                <KeyRound className="size-3.5 text-[#e8a054]" />
              </button>
              <button
                type="button"
                onClick={() => { setExpanded(false); onReplaySplash(); }}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-white"
                title="重放「推窗见光」开屏"
                aria-label="重放推窗见光开屏"
              >
                <Sun className="size-3.5 text-[#f2c078]" />
              </button>
              <button
                type="button"
                onClick={() => { setExpanded(false); onLogout(); }}
                className="pressable rounded-full p-1.5 text-white/75 hover:bg-white/12 hover:text-[#f2a6b3]"
                title={logoutLabel}
                aria-label={logoutLabel}
              >
                <LogOut className="size-3.5" />
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>
    </div>
  );
}

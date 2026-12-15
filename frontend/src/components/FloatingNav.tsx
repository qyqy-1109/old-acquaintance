import { motion } from "motion/react";
import { BookOpen, LogOut, MessageCircle, SlidersHorizontal, Sparkles } from "lucide-react";

export type ViewId = "chat" | "memory" | "world" | "kernel";

interface FloatingNavProps {
  active: ViewId;
  loopsCount: number;
  worldCount: number;
  hasIssues: boolean;
  userLabel: string;
  demo?: boolean;
  onSelect: (view: ViewId) => void;
  onLogout: () => void;
}

const ITEMS: Array<{ id: ViewId; label: string; Icon: typeof MessageCircle }> = [
  { id: "chat", label: "对话", Icon: MessageCircle },
  { id: "memory", label: "记忆与话头", Icon: Sparkles },
  { id: "world", label: "世界书", Icon: BookOpen },
  { id: "kernel", label: "内核与感官", Icon: SlidersHorizontal },
];

export function FloatingNav({
  active,
  loopsCount,
  worldCount,
  hasIssues,
  userLabel,
  demo = false,
  onSelect,
  onLogout,
}: FloatingNavProps) {
  const logoutLabel = demo ? "退出演示" : "退出登录";
  return (
    <>
      {/* 桌面端：左侧悬浮液态玻璃竖向胶囊（方案 E 标志性悬浮骨架） */}
      <motion.aside
        initial={{ opacity: 0, x: -12 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.42, delay: 0.08, ease: [0.23, 1, 0.32, 1] }}
        aria-label="主导航"
        className="glass-pill fixed top-1/2 left-5 z-20 hidden -translate-y-1/2 flex-col items-center justify-between gap-8 rounded-[28px] px-2.5 py-3.5 md:flex"
      >
        <nav className="flex flex-col items-center gap-2">
          {ITEMS.map(({ id, label, Icon }) => {
            const isActive = active === id;
            const badge = id === "memory" ? loopsCount : id === "world" ? worldCount : 0;
            return (
              <button
                key={id}
                type="button"
                data-view={id}
                aria-label={label}
                aria-current={isActive ? "page" : undefined}
                title={label}
                onClick={() => onSelect(id)}
                className={`pressable relative flex size-11 items-center justify-center rounded-2xl ${
                  isActive ? "text-celadon-deep" : "text-muted hover:text-ink"
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId="floating-nav-pill"
                    transition={{ type: "spring", duration: 0.38, bounce: 0 }}
                    className="absolute inset-0 rounded-2xl bg-celadon-soft/90 shadow-[inset_0_1px_0_rgba(255,255,255,0.9)]"
                  />
                )}
                <Icon className="relative z-10 size-[19px]" strokeWidth={isActive ? 2.1 : 1.75} />

                {/* 多色微标：话头用杏花橙，异常用莲粉 */}
                {id === "memory" && (hasIssues || badge > 0) && (
                  <span
                    className={`absolute top-2 right-2 z-20 size-2 rounded-full ring-2 ring-[#fffdf9] ${
                      hasIssues ? "bg-lotus" : "bg-apricot"
                    }`}
                  />
                )}
                {id === "world" && badge > 0 && (
                  <span className="absolute right-1.5 bottom-1.5 z-20 rounded-full bg-wisteria-soft px-1 text-[9px] font-medium text-wisteria-deep">
                    {badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="flex flex-col items-center gap-2 border-t border-line pt-3">
          <div
            className="flex size-9 items-center justify-center rounded-full border border-celadon/20 bg-gradient-to-br from-celadon-soft to-apricot-soft text-xs font-medium text-ink"
            title={userLabel}
          >
            {(userLabel || "我").slice(0, 1)}
          </div>
          <button
            type="button"
            onClick={onLogout}
            title={logoutLabel}
            aria-label={logoutLabel}
            className="pressable flex size-9 items-center justify-center rounded-xl text-faint hover:bg-lotus-soft/70 hover:text-lotus-deep"
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </motion.aside>

      {/* 移动端：底部极简悬浮胶囊 */}
      <nav
        aria-label="主导航"
        className="glass-pill fixed right-4 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] left-4 z-20 flex items-center justify-around rounded-full px-2 py-1.5 md:hidden"
      >
        {ITEMS.map(({ id, label, Icon }) => {
          const isActive = active === id;
          return (
            <button
              key={id}
              type="button"
              data-view={id}
              aria-current={isActive ? "page" : undefined}
              onClick={() => onSelect(id)}
              className={`pressable relative flex items-center gap-1.5 rounded-full px-3 py-2 text-xs ${
                isActive ? "bg-celadon-soft font-medium text-celadon-deep" : "text-muted"
              }`}
            >
              <Icon className="size-4" />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>
    </>
  );
}

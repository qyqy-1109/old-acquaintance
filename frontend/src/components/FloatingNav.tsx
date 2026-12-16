import { motion } from "motion/react";
import { Heart, MessageCircle, UserRound } from "lucide-react";

export type ViewId = "chat" | "memory" | "kernel";

interface FloatingNavProps {
  active: ViewId;
  loopsCount: number;
  avatarSrc?: string;
  kernelName?: string;
  hiddenOnMobile?: boolean;
  onSelect: (view: ViewId) => void;
}

const ITEMS: Array<{ id: ViewId; label: string; Icon: typeof MessageCircle }> = [
  { id: "chat", label: "聊天", Icon: MessageCircle },
  { id: "memory", label: "回忆", Icon: Heart },
  { id: "kernel", label: "她", Icon: UserRound },
];

export function FloatingNav({
  active,
  loopsCount,
  avatarSrc = "",
  kernelName = "她",
  hiddenOnMobile = false,
  onSelect,
}: FloatingNavProps) {
  function renderIcon(id: ViewId, Icon: typeof MessageCircle, isActive: boolean, compact = false) {
    if (id === "kernel" && avatarSrc) {
      return (
        <span
          className={`relative z-10 overflow-hidden rounded-full border transition-all ${
            compact ? "size-[18px]" : "size-[22px]"
          } ${isActive ? "border-celadon ring-2 ring-celadon/25" : "border-white/90"}`}
        >
          <img src={avatarSrc} alt={kernelName} className="h-full w-full object-cover" />
        </span>
      );
    }
    return (
      <Icon
        className={`relative z-10 ${compact ? "size-4" : "size-[19px]"}`}
        strokeWidth={isActive ? 2.1 : 1.75}
      />
    );
  }

  return (
    <>
      {/* 桌面端：左侧悬浮液态玻璃竖向胶囊（3 个亲密入口，舒展克制） */}
      <motion.aside
        initial={{ opacity: 0, x: -12 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.42, delay: 0.08, ease: [0.23, 1, 0.32, 1] }}
        aria-label="主导航"
        className="glass-pill fixed top-1/2 left-5 z-20 hidden -translate-y-1/2 flex-col items-center rounded-[28px] px-2.5 py-3.5 md:flex"
      >
        <nav className="flex flex-col items-center gap-2.5">
          {ITEMS.map(({ id, label, Icon }) => {
            const isActive = active === id;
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
                {renderIcon(id, Icon, isActive)}

                {/* 温和杏花微标：有惦记的事时轻轻亮起 */}
                {id === "memory" && loopsCount > 0 && (
                  <span className="absolute top-2 right-2 z-20 size-2 rounded-full bg-apricot ring-2 ring-[#fffdf9]" />
                )}
              </button>
            );
          })}
        </nav>
      </motion.aside>

      {/* 移动端：底部极简 3-Tab 悬浮玻璃胶囊（软键盘弹出时平滑下沉藏起） */}
      <nav
        aria-label="主导航"
        aria-hidden={hiddenOnMobile || undefined}
        className={`glass-pill fixed inset-x-4 bottom-[calc(0.6rem+env(safe-area-inset-bottom))] z-20 flex items-center justify-around gap-1 rounded-full px-2 py-1.5 transition-[transform,opacity] duration-200 ease-out md:hidden ${
          hiddenOnMobile
            ? "pointer-events-none translate-y-24 opacity-0"
            : "translate-y-0 opacity-100"
        }`}
      >
        {ITEMS.map(({ id, label, Icon }) => {
          const isActive = active === id;
          return (
            <button
              key={id}
              type="button"
              data-view={id}
              tabIndex={hiddenOnMobile ? -1 : 0}
              aria-current={isActive ? "page" : undefined}
              onClick={() => onSelect(id)}
              className={`pressable relative flex min-h-[42px] flex-1 items-center justify-center gap-1.5 rounded-full px-3 text-xs ${
                isActive ? "bg-celadon-soft font-medium text-celadon-deep" : "text-muted"
              }`}
            >
              {renderIcon(id, Icon, isActive, true)}
              <span>{label}</span>
              {id === "memory" && loopsCount > 0 && (
                <span className="size-1.5 rounded-full bg-apricot" />
              )}
            </button>
          );
        })}
      </nav>
    </>
  );
}

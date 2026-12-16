import { useEffect, useState } from "react";

export interface MobileKeyboardState {
  keyboardOpen: boolean;
  keyboardInset: number;
}

const KEYBOARD_OPEN_THRESHOLD_PX = 110;
const MOBILE_BREAKPOINT_PX = 768;

/**
 * 纯函数计算软键盘抬起高度与状态，过滤掉移动端地址栏收起（~60px）带来的误判。
 */
export function computeKeyboardState(
  innerHeight: number,
  visualHeight: number,
  offsetTop = 0,
): MobileKeyboardState {
  if (
    !Number.isFinite(innerHeight) ||
    !Number.isFinite(visualHeight) ||
    innerHeight <= 0 ||
    visualHeight <= 0
  ) {
    return { keyboardOpen: false, keyboardInset: 0 };
  }
  const safeOffsetTop = Number.isFinite(offsetTop) ? offsetTop : 0;
  const keyboardInset = Math.max(0, Math.round(innerHeight - visualHeight - safeOffsetTop));
  return {
    keyboardOpen: keyboardInset > KEYBOARD_OPEN_THRESHOLD_PX,
    keyboardInset,
  };
}

/**
 * 移动端 visualViewport 软键盘感知 Hook：
 * - 在移动端（window.innerWidth < 768）监听 visualViewport 的 resize / scroll；
 * - 软键盘弹出时写入 `--app-vvh: <visualHeight>px`，收起或桌面端时移除让 CSS 走 `100dvh`。
 */
export function useMobileKeyboard(): MobileKeyboardState {
  const [state, setState] = useState<MobileKeyboardState>({
    keyboardOpen: false,
    keyboardInset: 0,
  });

  useEffect(() => {
    if (typeof window === "undefined" || typeof document === "undefined") return;

    const rootStyle = document.documentElement.style;
    const vv = window.visualViewport;

    const update = () => {
      const isMobile = window.innerWidth < MOBILE_BREAKPOINT_PX;
      if (!isMobile || !vv) {
        rootStyle.removeProperty("--app-vvh");
        setState(prev =>
          prev.keyboardOpen || prev.keyboardInset !== 0
            ? { keyboardOpen: false, keyboardInset: 0 }
            : prev,
        );
        return;
      }

      const next = computeKeyboardState(window.innerHeight, vv.height, vv.offsetTop);
      if (next.keyboardOpen) {
        rootStyle.setProperty("--app-vvh", `${Math.round(vv.height)}px`);
      } else {
        rootStyle.removeProperty("--app-vvh");
      }

      setState(prev =>
        prev.keyboardOpen === next.keyboardOpen && prev.keyboardInset === next.keyboardInset
          ? prev
          : next,
      );
    };

    update();
    vv?.addEventListener("resize", update);
    vv?.addEventListener("scroll", update);
    window.addEventListener("resize", update);

    return () => {
      vv?.removeEventListener("resize", update);
      vv?.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
      rootStyle.removeProperty("--app-vvh");
    };
  }, []);

  return state;
}

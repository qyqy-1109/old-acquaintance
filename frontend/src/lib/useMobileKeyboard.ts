import { useEffect, useState } from "react";

export interface MobileKeyboardState {
  keyboardOpen: boolean;
  keyboardInset: number;
}

const KEYBOARD_OPEN_THRESHOLD_PX = 110;
const MOBILE_BREAKPOINT_PX = 768;

/**
 * 纯函数计算软键盘抬起高度与状态，同时兼容：
 * - iOS Safari / Android resizes-visual：window.innerHeight 不变、visualViewport.height 变小；
 * - Android Chrome interactive-widget=resizes-content：window.innerHeight 与 visualViewport.height 同步缩小，
 *   通过 baselineHeight（未弹键盘时的满屏高度）识别软键盘弹出并自动隐藏底部导航栏。
 */
export function computeKeyboardState(
  innerHeight: number,
  visualHeight: number,
  offsetTop = 0,
  baselineHeight = 0,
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
  const visualInset = Math.max(0, Math.round(innerHeight - visualHeight - safeOffsetTop));
  const safeBaseline = Number.isFinite(baselineHeight) && baselineHeight > 0 ? baselineHeight : innerHeight;
  const baselineInset = Math.max(0, Math.round(safeBaseline - visualHeight - safeOffsetTop));
  const keyboardInset = Math.max(visualInset, baselineInset);
  return {
    keyboardOpen: keyboardInset > KEYBOARD_OPEN_THRESHOLD_PX,
    keyboardInset,
  };
}

function isEditableFocused(): boolean {
  if (typeof document === "undefined") return false;
  const el = document.activeElement;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el as HTMLElement).isContentEditable === true;
}

/**
 * 移动端软键盘感知 Hook：
 * - 在移动端（window.innerWidth < 768）监听 visualViewport 与 window resize/focus；
 * - 软键盘弹出时同步 `--app-vvh: <visualHeight>px`，收起或桌面端时移除让 CSS 走 `100dvh`。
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
    let baselineHeight = Math.max(window.innerHeight || 0, vv?.height || 0);
    let lastWidth = window.innerWidth;

    const update = () => {
      const curWidth = window.innerWidth;
      const isMobile = curWidth < MOBILE_BREAKPOINT_PX;
      if (!isMobile) {
        rootStyle.removeProperty("--app-vvh");
        baselineHeight = window.innerHeight || 0;
        lastWidth = curWidth;
        setState(prev =>
          prev.keyboardOpen || prev.keyboardInset !== 0
            ? { keyboardOpen: false, keyboardInset: 0 }
            : prev,
        );
        return;
      }

      const curInner = window.innerHeight || 0;
      const curVisual = vv ? vv.height : curInner;
      const curOffsetTop = vv ? vv.offsetTop : 0;

      // 旋转屏幕（宽度变化）时重置满屏基线；未聚焦输入控件时同步刷新最大满屏高度
      if (Math.abs(curWidth - lastWidth) > 40) {
        baselineHeight = Math.max(curInner, curVisual);
        lastWidth = curWidth;
      } else if (!isEditableFocused()) {
        baselineHeight = Math.max(baselineHeight, curInner, curVisual);
      }

      const next = computeKeyboardState(curInner, curVisual, curOffsetTop, baselineHeight);
      if (next.keyboardOpen) {
        rootStyle.setProperty("--app-vvh", `${Math.round(curVisual)}px`);
      } else {
        rootStyle.removeProperty("--app-vvh");
      }

      setState(prev =>
        prev.keyboardOpen === next.keyboardOpen && prev.keyboardInset === next.keyboardInset
          ? prev
          : next,
      );
    };

    const delayedUpdate = () => window.setTimeout(update, 120);

    update();
    vv?.addEventListener("resize", update);
    vv?.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    window.addEventListener("focusin", delayedUpdate);
    window.addEventListener("focusout", delayedUpdate);

    return () => {
      vv?.removeEventListener("resize", update);
      vv?.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
      window.removeEventListener("focusin", delayedUpdate);
      window.removeEventListener("focusout", delayedUpdate);
      rootStyle.removeProperty("--app-vvh");
    };
  }, []);

  return state;
}

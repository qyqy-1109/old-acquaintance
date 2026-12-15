import { memo, useEffect, useMemo } from "react";
import { motion, useReducedMotion } from "motion/react";

interface SplashWindowProps {
  kernelName?: string;
  onFinish: () => void;
}

function greetingByHour(): string {
  const h = new Date().getHours();
  if (h >= 5 && h < 10) return "晨光正好 · 慢慢聊";
  if (h >= 10 && h < 13) return "晴日刚好 · 慢慢聊";
  if (h >= 13 && h < 17) return "午后刚好 · 慢慢聊";
  if (h >= 17 && h < 20) return "暮色正好 · 慢慢聊";
  return "夜色温柔 · 慢慢聊";
}

const DUST_MOTES = [
  { left: "58%", top: "24%", size: 4, dur: "5.2s", delay: "0.1s" },
  { left: "66%", top: "34%", size: 3, dur: "5.8s", delay: "0.6s" },
  { left: "74%", top: "22%", size: 5, dur: "4.9s", delay: "0.2s" },
  { left: "62%", top: "48%", size: 3.5, dur: "6.0s", delay: "1.0s" },
  { left: "79%", top: "40%", size: 4, dur: "5.4s", delay: "0.4s" },
  { left: "52%", top: "36%", size: 2.5, dur: "5.6s", delay: "0.8s" },
  { left: "44%", top: "56%", size: 3, dur: "5.1s", delay: "1.2s" },
  { left: "70%", top: "58%", size: 3.5, dur: "5.9s", delay: "0.3s" },
  { left: "84%", top: "28%", size: 3, dur: "4.8s", delay: "0.9s" },
  { left: "36%", top: "64%", size: 2.5, dur: "5.5s", delay: "0.7s" },
];

/** 水彩尤加利/竹叶柔影（纯径向渐变柔边，零 SVG feGaussianBlur 滤镜重绘，全程满帧） */
function BotanicalTopRight() {
  return (
    <svg
      viewBox="0 0 360 320"
      className="anim-leaf-right pointer-events-none absolute -top-4 -right-4 h-[46vh] max-h-[380px] w-auto select-none opacity-85"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="leafWashA" cx="45%" cy="45%" r="55%">
          <stop offset="0%" stopColor="#77ae9e" stopOpacity="0.62" />
          <stop offset="68%" stopColor="#89bdad" stopOpacity="0.44" />
          <stop offset="100%" stopColor="#9ccbbb" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="leafWashB" cx="50%" cy="50%" r="54%">
          <stop offset="0%" stopColor="#86baa9" stopOpacity="0.54" />
          <stop offset="70%" stopColor="#9ac8b9" stopOpacity="0.34" />
          <stop offset="100%" stopColor="#add5c8" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="leafShadowGrad" cx="50%" cy="50%" r="52%">
          <stop offset="0%" stopColor="#7aa89b" stopOpacity="0.18" />
          <stop offset="100%" stopColor="#7aa89b" stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* 柔和投影层 */}
      <g transform="translate(-14, 18)" fill="url(#leafShadowGrad)">
        <ellipse cx="290" cy="48" rx="28" ry="15" transform="rotate(-24 290 48)" />
        <ellipse cx="264" cy="84" rx="31" ry="16" transform="rotate(-38 264 84)" />
        <ellipse cx="236" cy="118" rx="26" ry="14" transform="rotate(-18 236 118)" />
        <ellipse cx="322" cy="108" rx="30" ry="15" transform="rotate(14 322 108)" />
        <ellipse cx="296" cy="148" rx="28" ry="14" transform="rotate(24 296 148)" />
      </g>
      {/* 主水彩枝叶层 */}
      <g>
        <path d="M356 8 C302 38, 254 88, 206 142" stroke="#7eb3a3" strokeWidth="2" strokeLinecap="round" fill="none" opacity="0.56" />
        <path d="M342 74 C312 118, 286 168, 268 230" stroke="#8abbad" strokeWidth="1.8" strokeLinecap="round" fill="none" opacity="0.5" />
        <path d="M298 18 C258 26, 212 44, 174 74" stroke="#8fc0b1" strokeWidth="1.6" strokeLinecap="round" fill="none" opacity="0.42" />

        <ellipse cx="310" cy="36" rx="25" ry="13" transform="rotate(-22 310 36)" fill="url(#leafWashA)" />
        <ellipse cx="272" cy="64" rx="29" ry="14" transform="rotate(-36 272 64)" fill="url(#leafWashA)" />
        <ellipse cx="242" cy="104" rx="25" ry="12" transform="rotate(-28 242 104)" fill="url(#leafWashB)" />
        <ellipse cx="212" cy="134" rx="21" ry="10.5" transform="rotate(-42 212 134)" fill="url(#leafWashB)" />

        <ellipse cx="246" cy="34" rx="22" ry="10.5" transform="rotate(-12 246 34)" fill="url(#leafWashB)" />
        <ellipse cx="204" cy="56" rx="21" ry="10" transform="rotate(-20 204 56)" fill="url(#leafWashB)" />

        <ellipse cx="328" cy="112" rx="27" ry="13" transform="rotate(18 328 112)" fill="url(#leafWashA)" />
        <ellipse cx="304" cy="154" rx="26" ry="13" transform="rotate(28 304 154)" fill="url(#leafWashB)" />
        <ellipse cx="282" cy="194" rx="23" ry="11.5" transform="rotate(20 282 194)" fill="url(#leafWashB)" />
        <ellipse cx="336" cy="186" rx="21" ry="10.5" transform="rotate(-14 336 186)" fill="url(#leafWashB)" />
      </g>
    </svg>
  );
}

function BotanicalBottomLeft() {
  return (
    <svg
      viewBox="0 0 320 280"
      className="anim-leaf-left pointer-events-none absolute -bottom-4 -left-4 h-[40vh] max-h-[330px] w-auto select-none opacity-85"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="leafWashBL1" cx="48%" cy="48%" r="55%">
          <stop offset="0%" stopColor="#77ae9e" stopOpacity="0.6" />
          <stop offset="68%" stopColor="#89bdad" stopOpacity="0.4" />
          <stop offset="100%" stopColor="#9ccbbb" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="leafWashBL2" cx="50%" cy="50%" r="54%">
          <stop offset="0%" stopColor="#88bcac" stopOpacity="0.52" />
          <stop offset="70%" stopColor="#9ac8b9" stopOpacity="0.32" />
          <stop offset="100%" stopColor="#add5c8" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="leafShadowBLGrad" cx="50%" cy="50%" r="52%">
          <stop offset="0%" stopColor="#78a699" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#78a699" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g transform="translate(14, -10)" fill="url(#leafShadowBLGrad)">
        <ellipse cx="64" cy="196" rx="30" ry="15" transform="rotate(-35 64 196)" />
        <ellipse cx="104" cy="224" rx="32" ry="16" transform="rotate(-16 104 224)" />
        <ellipse cx="48" cy="142" rx="26" ry="13" transform="rotate(-55 48 142)" />
      </g>
      <g>
        <path d="M6 272 C46 226, 86 182, 134 148" stroke="#7fb3a3" strokeWidth="2" strokeLinecap="round" fill="none" opacity="0.54" />
        <path d="M18 276 C36 220, 44 166, 46 112" stroke="#8cbbb0" strokeWidth="1.7" strokeLinecap="round" fill="none" opacity="0.46" />
        <path d="M26 276 C78 258, 128 242, 174 228" stroke="#8bbcac" strokeWidth="1.7" strokeLinecap="round" fill="none" opacity="0.44" />

        <ellipse cx="48" cy="212" rx="26" ry="13" transform="rotate(-36 48 212)" fill="url(#leafWashBL1)" />
        <ellipse cx="86" cy="182" rx="27" ry="13" transform="rotate(-30 86 182)" fill="url(#leafWashBL2)" />
        <ellipse cx="122" cy="156" rx="22" ry="11" transform="rotate(-24 122 156)" fill="url(#leafWashBL2)" />

        <ellipse cx="38" cy="152" rx="23" ry="11.5" transform="rotate(-68 38 152)" fill="url(#leafWashBL2)" />
        <ellipse cx="48" cy="116" rx="19" ry="10" transform="rotate(-76 48 116)" fill="url(#leafWashBL2)" />

        <ellipse cx="96" cy="248" rx="28" ry="13" transform="rotate(-14 96 248)" fill="url(#leafWashBL1)" />
        <ellipse cx="144" cy="236" rx="24" ry="11" transform="rotate(-18 144 236)" fill="url(#leafWashBL2)" />
      </g>
    </svg>
  );
}

/** 单扇宣纸木格窗棂纹理 */
function WindowLattice({ side }: { side: "left" | "right" }) {
  return (
    <div className="relative flex h-full w-full flex-col justify-between p-5 sm:p-10">
      <div className="relative h-full w-full rounded-[6px] border border-[#d6c9b4]/75 bg-[#fbf7ef]/45 shadow-[inset_0_0_32px_rgba(204,175,134,0.12)]">
        <div className="pointer-events-none absolute inset-x-0 top-1/3 h-px bg-[#d6c9b4]/60" />
        <div className="pointer-events-none absolute inset-x-0 top-2/3 h-px bg-[#d6c9b4]/60" />
        <div className="pointer-events-none absolute inset-y-0 left-1/2 w-px bg-[#d6c9b4]/55" />
        <div
          className={`absolute top-1/2 h-10 w-1.5 -translate-y-1/2 rounded-full bg-gradient-to-b from-[#d8b482] to-[#b58a57] opacity-80 shadow-xs ${
            side === "left" ? "right-3.5" : "left-3.5"
          }`}
        />
      </div>
    </div>
  );
}

export const SplashWindow = memo(function SplashWindow({ kernelName = "旧识", onFinish }: SplashWindowProps) {
  const reduced = useReducedMotion();
  const subtitle = useMemo(() => greetingByHour(), []);

  useEffect(() => {
    // 放缓到从容优雅的 3.15s（既看清推窗与树影斜阳，又绝不拖沓；轻触/按键随时秒跳过）
    const totalMs = reduced ? 900 : 3150;
    const timer = window.setTimeout(onFinish, totalMs);
    const modifierKeys = new Set(["Shift", "Control", "Alt", "Meta", "Tab"]);
    const onKey = (e: KeyboardEvent) => {
      if (modifierKeys.has(e.key)) return;
      window.removeEventListener("keydown", onKey);
      onFinish();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKey);
    };
  }, [onFinish, reduced]);

  return (
    <motion.div
      role="presentation"
      onClick={onFinish}
      initial={{ opacity: 1 }}
      exit={
        reduced
          ? { opacity: 0, transition: { duration: 0.3, ease: [0.23, 1, 0.32, 1] } }
          : {
              // 纯 GPU opacity + 轻微 scale 融出，移除全屏 blur 避免退场掉帧
              opacity: 0,
              scale: 1.016,
              transition: { duration: 0.56, ease: [0.22, 1, 0.36, 1] },
            }
      }
      style={{ willChange: "opacity, transform" }}
      className="fixed inset-0 z-50 flex cursor-pointer items-center justify-center overflow-hidden bg-[#faf6ee]"
      aria-label="点击跳过开屏动画"
    >
      {/* ==================== 第二段底景：晴窗斜阳树影（推窗同时丝滑显露） ==================== */}
      <motion.div
        className="sunlit-canvas absolute inset-0"
        style={{ willChange: "transform, opacity" }}
        initial={reduced ? { opacity: 1 } : { opacity: 0.65, scale: 1.028 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 1.45, delay: 0.16, ease: [0.22, 1, 0.36, 1] }}
      >
        {/* 右上斜射暖杏丁达尔阳光束（纯羽化渐变 + mask，零 filter: blur 性能消耗） */}
        <motion.div
          className="pointer-events-none absolute inset-0 overflow-hidden"
          style={{ willChange: "opacity" }}
          initial={reduced ? { opacity: 0.85 } : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 1.15, delay: 0.38, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="absolute -top-[22%] right-[2%] h-[148%] w-[32vw] min-w-[280px] -rotate-[28deg]">
            <div
              className="anim-beam h-full w-full"
              style={{
                background:
                  "linear-gradient(90deg, rgba(246,208,154,0) 0%, rgba(246,208,154,0.22) 26%, rgba(252,226,184,0.44) 50%, rgba(246,208,154,0.2) 74%, rgba(246,208,154,0) 100%)",
                maskImage: "linear-gradient(180deg, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.52) 52%, rgba(0,0,0,0) 92%)",
                WebkitMaskImage: "linear-gradient(180deg, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.52) 52%, rgba(0,0,0,0) 92%)",
              }}
            />
          </div>
          <div className="absolute -top-[18%] right-[20%] h-[138%] w-[20vw] min-w-[180px] -rotate-[28deg]">
            <div
              className="anim-beam h-full w-full"
              style={{
                background:
                  "linear-gradient(90deg, rgba(251,226,184,0) 0%, rgba(251,226,184,0.24) 30%, rgba(251,226,184,0.42) 50%, rgba(244,199,140,0.2) 72%, rgba(246,208,154,0) 100%)",
                maskImage: "linear-gradient(180deg, rgba(0,0,0,0.9) 0%, rgba(0,0,0,0.44) 55%, rgba(0,0,0,0) 90%)",
                WebkitMaskImage: "linear-gradient(180deg, rgba(0,0,0,0.9) 0%, rgba(0,0,0,0.44) 55%, rgba(0,0,0,0) 90%)",
                animationDelay: "1.1s",
              }}
            />
          </div>
          <div className="absolute -top-[14%] right-[-6%] h-[128%] w-[18vw] min-w-[160px] -rotate-[28deg]">
            <div
              className="anim-beam h-full w-full"
              style={{
                background:
                  "linear-gradient(90deg, rgba(235,176,106,0) 0%, rgba(235,176,106,0.18) 32%, rgba(245,204,148,0.32) 50%, rgba(235,176,106,0.15) 72%, rgba(246,208,154,0) 100%)",
                maskImage: "linear-gradient(180deg, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.38) 52%, rgba(0,0,0,0) 88%)",
                WebkitMaskImage: "linear-gradient(180deg, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.38) 52%, rgba(0,0,0,0) 88%)",
                animationDelay: "2.0s",
              }}
            />
          </div>
        </motion.div>

        {/* 水彩青绿枝叶柔影 */}
        <motion.div
          className="pointer-events-none absolute inset-0"
          style={{ willChange: "transform, opacity" }}
          initial={reduced ? { opacity: 0.9 } : { opacity: 0, scale: 0.975 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 1.15, delay: 0.55, ease: [0.22, 1, 0.36, 1] }}
        >
          <BotanicalTopRight />
          <BotanicalBottomLeft />
        </motion.div>

        {/* 暖光浮尘 */}
        {!reduced && (
          <motion.div
            className="pointer-events-none absolute inset-0"
            style={{ willChange: "opacity" }}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.95, delay: 0.72 }}
          >
            {DUST_MOTES.map((m, idx) => (
              <span
                key={idx}
                className="anim-dust absolute rounded-full"
                style={{
                  left: m.left,
                  top: m.top,
                  width: `${m.size}px`,
                  height: `${m.size}px`,
                  background: "radial-gradient(circle, rgba(255,248,232,0.95) 0%, rgba(238,186,118,0.55) 70%, transparent 100%)",
                  ["--dust-dur" as string]: m.dur,
                  ["--dust-delay" as string]: m.delay,
                }}
              />
            ))}
          </motion.div>
        )}

        {/* 画心主字标：旧识 + 实时时段温柔小字（纯 transform + opacity，零模糊重排） */}
        <div className="relative z-10 flex h-full w-full flex-col items-center justify-center px-6 text-center">
          <motion.h1
            className="font-serif text-6xl font-normal tracking-[0.2em] text-ink sm:text-7xl"
            style={{ textIndent: "0.2em", willChange: "transform, opacity" }}
            initial={
              reduced
                ? { opacity: 0 }
                : { opacity: 0, y: 14, scale: 0.985 }
            }
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.88, delay: reduced ? 0.08 : 0.82, ease: [0.22, 1, 0.36, 1] }}
          >
            {kernelName || "旧识"}
          </motion.h1>

          <motion.p
            className="mt-5 font-serif text-base tracking-[0.18em] text-muted sm:text-lg"
            style={{ textIndent: "0.18em", willChange: "transform, opacity" }}
            initial={
              reduced
                ? { opacity: 0 }
                : { opacity: 0, y: 11 }
            }
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.82, delay: reduced ? 0.16 : 1.14, ease: [0.22, 1, 0.36, 1] }}
          >
            {subtitle}
          </motion.p>
        </div>
      </motion.div>

      {/* ==================== 第一段前景：双开宣纸木格窗 3D 从容推开 ==================== */}
      {!reduced && (
        <div className="window-stage pointer-events-none absolute inset-0 z-20 flex">
          {/* 中缝初始暖阳光丝（纯羽化渐变，零 filter: blur） */}
          <motion.div
            className="absolute inset-y-0 left-1/2 z-30 w-24 -translate-x-1/2"
            style={{
              background:
                "linear-gradient(90deg, rgba(246,204,142,0) 0%, rgba(246,204,142,0.52) 40%, rgba(255,240,206,0.88) 50%, rgba(246,204,142,0.52) 60%, rgba(246,204,142,0) 100%)",
              willChange: "transform, opacity",
            }}
            initial={{ opacity: 0.88, scaleX: 0.25 }}
            animate={{ opacity: 0, scaleX: 3.8 }}
            transition={{ duration: 0.98, delay: 0.18, ease: [0.22, 1, 0.36, 1] }}
          />

          {/* 左扇窗扉：先静候 0.22s，再从容推开 1.28s，后半段丝滑淡出 */}
          <motion.div
            className="window-shutter-left h-full w-1/2 border-r border-[#d4c3aa]/80"
            initial={{ rotateY: 0, x: "0%", opacity: 1 }}
            animate={{ rotateY: -88, x: "-14%", opacity: [1, 0.96, 0] }}
            transition={{
              rotateY: { duration: 1.28, delay: 0.22, ease: [0.22, 1, 0.36, 1] },
              x: { duration: 1.28, delay: 0.22, ease: [0.22, 1, 0.36, 1] },
              opacity: { duration: 1.28, delay: 0.22, times: [0, 0.52, 1], ease: "easeOut" },
            }}
          >
            <WindowLattice side="left" />
          </motion.div>

          {/* 右扇窗扉 */}
          <motion.div
            className="window-shutter-right h-full w-1/2 border-l border-[#d4c3aa]/80"
            initial={{ rotateY: 0, x: "0%", opacity: 1 }}
            animate={{ rotateY: 88, x: "14%", opacity: [1, 0.96, 0] }}
            transition={{
              rotateY: { duration: 1.28, delay: 0.22, ease: [0.22, 1, 0.36, 1] },
              x: { duration: 1.28, delay: 0.22, ease: [0.22, 1, 0.36, 1] },
              opacity: { duration: 1.28, delay: 0.22, times: [0, 0.52, 1], ease: "easeOut" },
            }}
          >
            <WindowLattice side="right" />
          </motion.div>
        </div>
      )}

      {/* 右下角极轻跳过提示 */}
      <motion.span
        className="pointer-events-none absolute right-6 bottom-5 z-30 text-[11px] tracking-wider text-faint"
        initial={{ opacity: 0 }}
        animate={{ opacity: 0.72 }}
        transition={{ delay: 1.2, duration: 0.45 }}
      >
        轻触任意处进入
      </motion.span>
    </motion.div>
  );
});

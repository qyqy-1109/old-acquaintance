import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { Eye, RefreshCw, Volume2, WifiOff } from "lucide-react";
import {
  ApiClient,
  type AppStateData,
  type ChatMessage,
  type ClientLocation,
  type HealthData,
  type MediaAttachment,
  type MemoryItem,
} from "@/lib/api";
import { readEvents } from "@/lib/sse";
import { BubbleSplitter, MARK } from "@/lib/bubbles";
import { AudioPlayer } from "@/lib/audio";
import { LIMITS } from "@/lib/labels";
import { SplashWindow } from "@/components/SplashWindow";
import { DynamicIsland, type IslandStatus } from "@/components/DynamicIsland";
import { FloatingNav, type ViewId } from "@/components/FloatingNav";
import { ChatView, type DisplayMessage } from "@/components/ChatView";
import { MemoryView } from "@/components/MemoryView";
import { WorldView } from "@/components/WorldView";
import { KernelView } from "@/components/KernelView";
import { AuthEntry } from "@/components/AuthEntry";
import {
  FeedbackModal,
  LegacyClaimModal,
  SearchModal,
  SessionsModal,
  SettingsModal,
} from "@/components/Modals";

function splitStoredText(text: string): string[] {
  const parts = String(text || "")
    .split(MARK)
    .map(s => s.trim())
    .filter(Boolean);
  return parts.length ? parts : [String(text || "")];
}

function toDisplayMessages(raw: ChatMessage[]): DisplayMessage[] {
  return raw.map(m => ({
    id: `seq-${m.seq}-${m.ts}`,
    seq: m.seq,
    role: m.role,
    bubbles: m.role === "assistant" ? splitStoredText(m.content) : [m.content],
  }));
}

const DEMO_STATE: AppStateData = {
  model: "演示对话模型",
  vision_model: "演示视觉模型",
  kernel: {
    name: "旧识",
    core: "温和、清醒、不装熟、不演剧本。记得你提过的小事，但也允许大片安静的留白；开心时接住你的光，累的时候不急着给人生建议。",
    principles: [
      "不捏造记忆或虚构天气、地点与视频细节",
      "工具只在真正需要时静默调用，平时零打扰",
      "保持平等克制的陪伴感，不讨好、不说教",
    ],
    has_avatar: false,
    updated_at: Date.now() / 1000,
  },
  stats: { facts: 3, constraints: 2, missing_vec: 0, session_messages: 3, total_messages: 3 },
  constraints: [
    { id: 1, text: "晚上十一点后聊天尽量简短，不展开长篇讨论", kind: "constraint", ts: 1700000000 },
    { id: 2, text: "称呼直接叫名字即可，不用敬语", kind: "constraint", ts: 1700000000 },
  ],
  open_loops: [
    {
      id: 1,
      topic: "周末带年糕去打疫苗",
      summary: "约了周六上午城西那家宠物诊所，记得带免疫本",
      due_date: "周六",
      status: "open",
      updated_at: Date.now() / 1000,
    },
  ],
  world: [
    {
      id: 1,
      subject: "年糕",
      aliases: ["橘猫", "小胖"],
      content: "家里养了三年的大橘，喜欢趴在飘窗晒下午三点的太阳，一听到开罐头声就冲过来。",
      updated_at: Date.now() / 1000,
    },
    {
      id: 2,
      subject: "梧桐小馆",
      aliases: ["老街咖啡"],
      content: "离家步行十分钟的安静手冲店，窗边位子常年有一盆龟背竹，桂花拿铁很稳。",
      updated_at: Date.now() / 1000,
    },
  ],
  tools: {
    enabled: ["recall_memory", "get_location", "get_weather", "search_places", "watch_video", "view_image"],
    amap_ready: true,
    amap_city: "杭州",
    vision_ready: true,
    tts_enabled: false,
    tts_ready: false,
    geo_local_enabled: false,
  },
  memory_issues: [],
  layers: {
    memory_write: { status: "ok", detail: "SQLite V2 · 5 条记忆" },
    summary: { status: "ok", detail: "会话摘要就绪" },
    recall: { status: "ok", detail: "语义检索 · 0 缺向量" },
    tools: { status: "ok", detail: "视觉 / 天气 / 位置待命" },
  },
  sessions: {
    current: "demo",
    items: [{ id: "demo", title: "晴日午后 · 演示", created_at: 0, updated_at: 0, message_count: 3, active: true }],
  },
};

const DEMO_MEMORIES: MemoryItem[] = [
  ...DEMO_STATE.constraints,
  { id: 3, text: "偏爱暖色调和干净有呼吸感的界面，不喜欢过度花哨的装饰", kind: "fact", ts: 1700000001 },
  { id: 4, text: "住处阳台朝西，晴天傍晚常有很好看的橘色晚霞", kind: "fact", ts: 1700000002 },
  { id: 5, text: "喝手冲偏浅烘果酸调，不太喝焦苦深烘", kind: "fact", ts: 1700000003 },
];

const DEMO_MESSAGES: DisplayMessage[] = [
  {
    id: "demo-1",
    role: "user",
    bubbles: ["刚在阳台拍了段晚霞，年糕一直趴在栏杆边发呆，顺便帮我看看明天适合出门逛逛吗？"],
    attachments: [
      {
        id: "demo-vid",
        kind: "video",
        mime: "video/mp4",
        filename: "阳台晚霞与年糕.mp4",
        size: 1843200,
      },
    ],
  },
  {
    id: "demo-2",
    role: "assistant",
    bubbles: [
      "刚看完这段短视频——风把窗帘吹得微微鼓起来，年糕眯着眼晒着橘金色余晖，尾巴尖还慢悠悠地晃了两下，看着就让人心里松了一截。",
      "顺手查了杭州明天天气，晴转多云，16°C 到 23°C，东南风 2 级，很适合下午去梧桐小馆坐会儿，或者顺路带年糕早点把疫苗打了。",
    ],
    recalled: [{ subject: "年糕", text: "喜欢趴在飘窗晒下午三点的太阳" }],
    tools: [
      { name: "watch_video", ok: true, summary: "抽取 6 帧关键画面：西晒橘色晚霞、橘猫伏于阳台木栏" },
      { name: "get_weather", ok: true, summary: "杭州明日晴转多云 16~23°C，微风适宜外出" },
    ],
  },
];

interface ToastItem {
  id: number;
  text: string;
  tone: "ok" | "err" | "audio";
}

export function App() {
  const [showSplash, setShowSplash] = useState(true);
  const [booting, setBooting] = useState(true);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [authenticated, setAuthenticated] = useState(false);
  const [demo, setDemo] = useState(false);

  const [view, setView] = useState<ViewId>("chat");
  const [draft, setDraft] = useState("");
  const [stateData, setStateData] = useState<AppStateData | null>(null);
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memFilter, setMemFilter] = useState<"" | "fact" | "constraint">("");
  const [avatarSrc, setAvatarSrc] = useState("");
  const [attachments, setAttachments] = useState<MediaAttachment[]>([]);
  const [clientLocation, setClientLocation] = useState<ClientLocation | null>(null);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [sending, setSending] = useState(false);
  const [islandStatus, setIslandStatus] = useState<IslandStatus>({ mode: "idle", label: "旧识" });

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [legacyOpen, setLegacyOpen] = useState(false);
  const [toast, setToast] = useState<ToastItem | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const islandTimerRef = useRef<number | null>(null);
  const avatarUrlRef = useRef<string>("");
  const previewUrlsRef = useRef<Set<string>>(new Set());
  const memFilterRef = useRef<"" | "fact" | "constraint">("");

  const trackPreviewUrl = useCallback((url?: string) => {
    if (url) previewUrlsRef.current.add(url);
  }, []);

  const revokePreviewUrl = useCallback((url?: string) => {
    if (!url) return;
    URL.revokeObjectURL(url);
    previewUrlsRef.current.delete(url);
  }, []);

  const revokeAllPreviewUrls = useCallback(() => {
    for (const url of previewUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    previewUrlsRef.current.clear();
  }, []);

  const notify = useCallback((text: string, tone: "ok" | "err" | "audio" = "ok") => {
    setToast({ id: Date.now(), text, tone });
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(null), tone === "audio" ? 6000 : 3200);
  }, []);

  const flashIsland = useCallback((next: IslandStatus, holdMs = 0) => {
    if (islandTimerRef.current) {
      window.clearTimeout(islandTimerRef.current);
      islandTimerRef.current = null;
    }
    setIslandStatus(next);
    if (holdMs > 0) {
      islandTimerRef.current = window.setTimeout(() => {
        setIslandStatus({ mode: "idle", label: "旧识" });
      }, holdMs);
    }
  }, []);

  const api = useMemo(
    () =>
      new ApiClient(() => {
        revokeAllPreviewUrls();
        setAttachments([]);
        setAuthenticated(false);
        setDemo(false);
        notify("登录已失效，请重新登录", "err");
      }),
    [notify, revokeAllPreviewUrls],
  );

  const audio = useMemo(
    () =>
      new AudioPlayer({
        onBlocked: () => notify("浏览器拦截了自动播音，轻点此处播放", "audio"),
      }),
    [notify],
  );

  const loadAvatar = useCallback(async () => {
    try {
      const blob = await api.avatar();
      if (avatarUrlRef.current) URL.revokeObjectURL(avatarUrlRef.current);
      const url = URL.createObjectURL(blob);
      avatarUrlRef.current = url;
      setAvatarSrc(url);
    } catch {
      if (avatarUrlRef.current) {
        URL.revokeObjectURL(avatarUrlRef.current);
        avatarUrlRef.current = "";
      }
      setAvatarSrc("");
    }
  }, [api]);

  const loadMemories = useCallback(
    async (kind: "" | "fact" | "constraint" = memFilterRef.current) => {
      if (demo) {
        setMemories(kind ? DEMO_MEMORIES.filter(m => m.kind === kind) : DEMO_MEMORIES);
        return;
      }
      const data = await api.memories(kind);
      setMemories(data.items || []);
    },
    [api, demo],
  );

  const loadWorkspace = useCallback(
    async (kind: "" | "fact" | "constraint" = memFilterRef.current) => {
      const st = await api.state();
      setStateData(st);
      setTtsEnabled(Boolean(st.tools?.tts_enabled && st.tools?.tts_ready));
      const curSession = st.sessions?.current || "default";
      const [msgRes, memRes] = await Promise.all([
        api.sessionMessages(curSession),
        api.memories(kind),
      ]);
      setMessages(toDisplayMessages(msgRes.messages || []));
      setMemories(memRes.items || []);
      if (st.kernel?.has_avatar) {
        void loadAvatar();
      } else {
        if (avatarUrlRef.current) {
          URL.revokeObjectURL(avatarUrlRef.current);
          avatarUrlRef.current = "";
        }
        setAvatarSrc("");
      }
    },
    [api, loadAvatar],
  );

  const boot = useCallback(async () => {
    setBooting(true);
    try {
      const h = await api.health();
      setHealth(h);
      if (!h.keys_ready) {
        setAuthenticated(false);
        return;
      }
      if (h.auth_required) {
        if (api.restoreIdentity()) {
          try {
            await api.me();
            setAuthenticated(true);
            await loadWorkspace();
            const leg = await api.legacyStatus().catch(() => ({ available: false }));
            if (leg.available) setLegacyOpen(true);
            return;
          } catch {
            api.clearIdentity();
          }
        }
        setAuthenticated(false);
      } else {
        setAuthenticated(true);
        await loadWorkspace();
      }
    } catch (err) {
      setHealth(null);
      notify(err instanceof Error ? err.message : "无法连接到旧识后端", "err");
    } finally {
      setBooting(false);
    }
  }, [api, loadWorkspace, notify]);

  useEffect(() => {
    void boot();
    return () => {
      abortRef.current?.abort();
      audio.stop();
      if (avatarUrlRef.current) URL.revokeObjectURL(avatarUrlRef.current);
      revokeAllPreviewUrls();
    };
  }, [boot, audio, revokeAllPreviewUrls]);

  // 全局 Cmd/Ctrl + K 快捷唤起搜索弹窗
  useEffect(() => {
    if (!authenticated) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(v => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [authenticated]);

  function enterDemo() {
    setDemo(true);
    setAuthenticated(true);
    setStateData(DEMO_STATE);
    setMessages(DEMO_MESSAGES);
    setMemFilter("");
    memFilterRef.current = "";
    setMemories(DEMO_MEMORIES);
    setView("chat");
    flashIsland({ mode: "done", label: "已进入晴日青釉演示模式", tool: "world" }, 2800);
  }

  async function handleLogout() {
    abortRef.current?.abort();
    audio.stop();
    revokeAllPreviewUrls();
    setAttachments([]);
    setDraft("");
    setSettingsOpen(false);
    setSessionsOpen(false);
    setSearchOpen(false);
    setFeedbackOpen(false);
    if (demo) {
      setDemo(false);
      setAuthenticated(false);
      setMessages([]);
      setStateData(null);
      await boot();
      return;
    }
    await api.logout();
    setAuthenticated(false);
    setMessages([]);
    setStateData(null);
    await boot();
  }

  function handleRequestLocation() {
    if (!navigator.geolocation) {
      notify("当前浏览器不支持定位，可在设置页填写兜底城市", "err");
      return;
    }
    flashIsland({ mode: "working", label: "获取大致位置中…", tool: "get_location" });
    navigator.geolocation.getCurrentPosition(
      pos => {
        // 500m 模糊保护隐私，仅驻留内存不落盘
        const lat = Math.round(pos.coords.latitude * 200) / 200;
        const lon = Math.round(pos.coords.longitude * 200) / 200;
        setClientLocation({ lat, lon });
        flashIsland({ mode: "done", label: "已按需授权大致位置（500m 模糊）", tool: "get_location" }, 2600);
      },
      () => {
        flashIsland({ mode: "error", label: "未授权定位，将使用兜底城市", tool: "get_location" }, 2600);
      },
      { enableHighAccuracy: false, timeout: 8000 },
    );
  }

  async function handleUploadFile(file: File) {
    if (demo) return;
    const uploadTool = file.type.startsWith("video/") ? "watch_video" : "view_image";
    flashIsland({
      mode: "working",
      label: file.type.startsWith("video/") ? "上传短视频中…" : "上传图片中…",
      tool: uploadTool,
    });
    try {
      const res = await api.uploadMedia(file);
      const previewUrl = file.type.startsWith("image/") ? URL.createObjectURL(file) : undefined;
      trackPreviewUrl(previewUrl);
      const keepCount = Math.max(0, LIMITS.maxAttachments - 1);
      setAttachments(prev => {
        const evicted = prev.length >= LIMITS.maxAttachments ? prev.slice(0, prev.length - keepCount) : [];
        for (const item of evicted) {
          revokePreviewUrl(item.previewUrl);
        }
        return [...(keepCount > 0 ? prev.slice(-keepCount) : []), { ...res.item, previewUrl }];
      });
      flashIsland({ mode: "done", label: `已附加 ${file.name}`, tool: uploadTool }, 2000);
    } catch (err) {
      flashIsland({ mode: "error", label: "附件上传失败" }, 2200);
      notify(err instanceof Error ? err.message : "上传失败", "err");
    }
  }

  function handleRemoveAttachment(id: string) {
    setAttachments(prev => {
      const target = prev.find(a => a.id === id);
      revokePreviewUrl(target?.previewUrl);
      return prev.filter(a => a.id !== id);
    });
  }

  async function handleSend(text: string) {
    if (sending || demo) return;
    const trimmed = text.trim();
    if (!trimmed && !attachments.length) return;

    // 斜杠命令快捷直达
    if (trimmed.startsWith("/") && !attachments.length) {
      try {
        const res = await api.command(trimmed);
        notify(res.output || "命令已执行", "ok");
        await loadWorkspace();
      } catch (err) {
        notify(err instanceof Error ? err.message : "命令执行失败", "err");
      }
      return;
    }

    const currentAttachments = [...attachments];
    setAttachments([]);

    const userMsgId = `u-${Date.now()}`;
    const userMsg: DisplayMessage = {
      id: userMsgId,
      role: "user",
      bubbles: [trimmed || "帮我看看这个附件"],
      attachments: currentAttachments,
    };
    const botId = `a-${Date.now() + 1}`;
    const botPlaceholder: DisplayMessage = {
      id: botId,
      role: "assistant",
      bubbles: [""],
      pendingLabel: "正在倾听…",
    };

    setMessages(prev => [...prev, userMsg, botPlaceholder]);
    setSending(true);
    flashIsland({ mode: "working", label: "正在组织回复…" });

    const ac = new AbortController();
    abortRef.current = ac;

    let audioStarted = false;
    const splitter = new BubbleSplitter({
      onMessage(chunk, index) {
        setMessages(prev =>
          prev.map(m => {
            if (m.id !== botId) return m;
            const next = [...m.bubbles];
            next[index] = chunk;
            return { ...m, bubbles: next, pendingLabel: undefined };
          }),
        );
      },
    });

    try {
      const res = await api.chatStream(
        {
          message: trimmed,
          attachments: currentAttachments.map(a => a.id),
          location: clientLocation || undefined,
        },
        ac.signal,
      );

      await readEvents(
        res,
        ev => {
          if (ev.type === "meta" && ev.recalled?.length) {
            setMessages(prev =>
              prev.map(m => (m.id === botId ? { ...m, recalled: ev.recalled } : m)),
            );
            flashIsland({ mode: "working", label: "翻到了相关旧事…", tool: "world" });
          } else if (ev.type === "status") {
            const label = ev.label || "查询中…";
            const explicitTool = (ev as typeof ev & { tool?: string }).tool;
            const toolHint =
              explicitTool ||
              (label.includes("天气")
                ? "get_weather"
                : label.includes("视频")
                ? "watch_video"
                : label.includes("图")
                ? "view_image"
                : label.includes("地点") || label.includes("位置")
                ? "search_places"
                : "recall_memory");
            flashIsland({ mode: "working", label, tool: toolHint });
            setMessages(prev =>
              prev.map(m => (m.id === botId && !m.bubbles[0] ? { ...m, pendingLabel: label } : m)),
            );
          } else if (ev.type === "tool_trace" && ev.items?.length) {
            setMessages(prev =>
              prev.map(m =>
                m.id === botId ? { ...m, tools: [...(m.tools || []), ...(ev.items || [])] } : m,
              ),
            );
          } else if (ev.type === "delta" && ev.text) {
            splitter.push(ev.text);
          } else if (ev.type === "bubble_break") {
            splitter.breakBubble();
          } else if (ev.type === "done") {
            splitter.end();
            if (ev.tools?.length) {
              setMessages(prev =>
                prev.map(m => (m.id === botId ? { ...m, tools: ev.tools } : m)),
              );
            }
            const firstTool = ev.tools?.[0]?.name;
            flashIsland(
              {
                mode: "done",
                label: ev.tools?.length ? "已核验并整理记忆" : "对话已保存",
                tool: firstTool,
              },
              2200,
            );
          } else if (ev.type === "audio" && ev.wav_b64 && ttsEnabled) {
            if (!audioStarted) {
              audioStarted = true;
              audio.reset();
            }
            audio.pushBase64(ev.wav_b64);
          } else if (ev.type === "audio_end" && audioStarted) {
            audio.end();
          }
        },
        ac.signal,
      );

      // 清除空占位气泡，杜绝空 done 残留脉冲「正在倾听…」
      setMessages(prev =>
        prev
          .map(m => (m.id === botId ? { ...m, pendingLabel: undefined } : m))
          .filter(m => !(m.id === botId && m.bubbles.every(b => !b.trim()))),
      );

      // 轻刷右侧状态统计并合并真实 seq，保留刚收到的 tools / recalled / attachments 展示
      const st = await api.state().catch(() => null);
      if (st) setStateData(st);
      const cur = st?.sessions?.current || stateData?.sessions?.current || "default";
      const msgRes = await api.sessionMessages(cur).catch(() => null);
      if (msgRes?.messages?.length) {
        const list = msgRes.messages;
        let serverBot: ChatMessage | undefined;
        let serverUser: ChatMessage | undefined;
        for (let i = list.length - 1; i >= 0; i--) {
          const item = list[i];
          if (!serverBot && item.role === "assistant") {
            serverBot = item;
          } else if (!serverUser && item.role === "user") {
            serverUser = item;
            break;
          }
        }
        setMessages(prev =>
          prev.map(m => {
            if (m.id === userMsgId && serverUser) {
              return { ...m, seq: serverUser.seq };
            }
            if (m.id === botId && serverBot) {
              return { ...m, seq: serverBot.seq, pendingLabel: undefined };
            }
            return m;
          }),
        );
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        splitter.end();
        setMessages(prev =>
          prev
            .map(m => (m.id === botId ? { ...m, pendingLabel: undefined } : m))
            .filter(m => !(m.id === botId && m.bubbles.every(b => !b.trim()))),
        );
        flashIsland({ mode: "idle", label: stateData?.kernel.name || "旧识" });
      } else {
        const msg = err instanceof Error ? err.message : "发送失败";
        flashIsland({ mode: "error", label: "回复中断" }, 2600);
        notify(msg, "err");
        setMessages(prev =>
          prev
            .map(m => (m.id === botId ? { ...m, pendingLabel: undefined } : m))
            .filter(m => !(m.id === botId && m.bubbles.every(b => !b.trim()))),
        );
      }
    } finally {
      setSending(false);
      abortRef.current = null;
    }
  }

  function handleStop() {
    abortRef.current?.abort();
    audio.stop();
  }

  async function handleCopyText(text: string): Promise<boolean> {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("剪贴板不可用");
      }
      await navigator.clipboard.writeText(text);
      notify("已复制到剪贴板", "ok");
      return true;
    } catch {
      notify("浏览器未允许写入剪贴板，请手动选中复制", "err");
      return false;
    }
  }

  async function handleToggleTts() {
    if (demo) {
      setTtsEnabled(v => !v);
      return;
    }
    const next = !ttsEnabled;
    try {
      await api.saveSettings({ WB_TTS_ENABLED: next ? "1" : "0" });
      setTtsEnabled(next);
      if (!next) audio.stop();
      notify(next ? "语音朗读已开启" : "语音朗读已关闭", "ok");
    } catch (err) {
      notify(err instanceof Error ? err.message : "切换失败", "err");
    }
  }

  async function handleExportZip() {
    if (demo) {
      notify("演示模式下不导出数据", "err");
      return;
    }
    try {
      const blob = await api.exportZip();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "old-acquaintance-export.zip";
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      notify("V2 数据备份已开始下载", "ok");
    } catch (err) {
      notify(err instanceof Error ? err.message : "导出失败", "err");
    }
  }

  const handleFinishSplash = useCallback(() => {
    setShowSplash(false);
  }, []);

  const kernelName = stateData?.kernel.name || "旧识";
  const userLabel = demo ? "演示" : api.username || "本机";

  return (
    <MotionConfig reducedMotion="user">
      {/* 两段式「推窗见光 · 晴窗树影」丝滑开屏 */}
      <AnimatePresence>
        {showSplash && (
          <SplashWindow kernelName={kernelName} onFinish={handleFinishSplash} />
        )}
      </AnimatePresence>

      {booting && !authenticated ? (
        <div className="sunlit-canvas flex min-h-screen items-center justify-center">
          <p className="font-serif text-sm tracking-[0.2em] text-muted">连接旧识中…</p>
        </div>
      ) : !authenticated && !health ? (
        <div className="sunlit-canvas flex h-full w-full items-center justify-center overflow-y-auto px-4 py-12">
          <motion.div
            initial={{ opacity: 0, y: 12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.36, ease: [0.23, 1, 0.32, 1] }}
            className="glass-pill my-auto w-full max-w-[420px] rounded-[32px] p-8 text-center"
          >
            <div className="mx-auto mb-4 flex size-12 items-center justify-center rounded-2xl bg-lotus-soft text-lotus-deep">
              <WifiOff className="size-5" />
            </div>
            <h1 className="font-serif text-2xl tracking-[0.08em] text-ink">无法连接到旧识后端</h1>
            <p className="mt-2.5 text-xs leading-6 text-muted">
              请确认本地后端服务已经启动，或先进入离线演示模式体验「晴日青釉」界面。
            </p>
            <div className="mt-6 flex flex-col gap-2.5 sm:flex-row">
              <button
                type="button"
                onClick={() => void boot()}
                className="pressable inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-gradient-to-br from-celadon to-celadon-light px-5 py-2.5 text-xs font-medium text-white shadow-[0_8px_20px_-6px_rgba(61,143,125,0.55)] hover:brightness-105"
              >
                <RefreshCw className="size-3.5" />
                <span>重新连接</span>
              </button>
              <button
                type="button"
                onClick={enterDemo}
                className="pressable inline-flex flex-1 items-center justify-center gap-1.5 rounded-full border border-line bg-white/85 px-5 py-2.5 text-xs font-medium text-ink hover:border-celadon/40 hover:text-celadon-deep"
              >
                <Eye className="size-3.5 text-celadon" />
                <span>进入离线演示</span>
              </button>
            </div>
          </motion.div>
        </div>
      ) : !authenticated && health ? (
        <AuthEntry
          api={api}
          health={health}
          onAuthenticated={async () => {
            setDemo(false);
            setAuthenticated(true);
            await boot();
          }}
          onEnterDemo={enterDemo}
          onReplaySplash={() => setShowSplash(true)}
          onNotify={(m, t) => notify(m, t)}
        />
      ) : (
        <div className="sunlit-canvas relative h-screen w-screen overflow-hidden">
          {/* 顶部中央灵动岛 */}
          <DynamicIsland
            kernelName={kernelName}
            status={islandStatus}
            ttsEnabled={ttsEnabled}
            demo={demo}
            onToggleTts={() => void handleToggleTts()}
            onOpenSearch={() => setSearchOpen(true)}
            onOpenSessions={() => setSessionsOpen(true)}
            onOpenSettings={() => setSettingsOpen(true)}
            onReplaySplash={() => setShowSplash(true)}
            onLogout={() => void handleLogout()}
          />

          {/* 左侧悬浮液态玻璃导航胶囊 */}
          <FloatingNav
            active={view}
            loopsCount={stateData?.open_loops.length || 0}
            worldCount={stateData?.world.length || 0}
            hasIssues={Boolean(stateData?.memory_issues.length)}
            userLabel={userLabel}
            demo={demo}
            onSelect={next => {
              setView(next);
              if (next === "memory" && !demo) void loadMemories(memFilterRef.current);
            }}
            onLogout={() => void handleLogout()}
          />

          {/* 主视图区域 */}
          <main className="h-full w-full">
            <AnimatePresence mode="wait">
              {view === "chat" && (
                <motion.div
                  key="view-chat"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                  className="h-full w-full"
                >
                  <ChatView
                    messages={messages}
                    sending={sending}
                    demo={demo}
                    draft={draft}
                    onDraftChange={setDraft}
                    attachments={attachments}
                    clientLocation={clientLocation}
                    onSend={text => void handleSend(text)}
                    onStop={handleStop}
                    onUploadFile={file => void handleUploadFile(file)}
                    onRemoveAttachment={handleRemoveAttachment}
                    onRequestLocation={handleRequestLocation}
                    onDeleteMessage={async seq => {
                      if (demo) return;
                      const cur = stateData?.sessions.current || "default";
                      try {
                        await api.deleteMessage(cur, seq);
                        setMessages(prev => prev.filter(m => m.seq !== seq));
                        const st = await api.state().catch(() => null);
                        if (st) setStateData(st);
                        notify("已删除消息", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "删除消息失败", "err");
                      }
                    }}
                    onOpenFeedback={() => setFeedbackOpen(true)}
                    onCopy={handleCopyText}
                  />
                </motion.div>
              )}

              {view === "memory" && (
                <motion.div
                  key="view-memory"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                  className="h-full w-full"
                >
                  <MemoryView
                    stateData={stateData}
                    memories={memories}
                    filter={memFilter}
                    onFilterChange={next => {
                      setMemFilter(next);
                      memFilterRef.current = next;
                      void loadMemories(next);
                    }}
                    onCreateLoop={async (topic, summary) => {
                      if (demo) {
                        notify("演示模式下为只读", "err");
                        throw new Error("readonly");
                      }
                      try {
                        await api.createLoop(topic, summary);
                        await loadWorkspace(memFilterRef.current);
                        notify("已挂起话头", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "挂起话头失败", "err");
                        throw err;
                      }
                    }}
                    onCloseLoop={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.closeLoop(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("话头已结案", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "结案失败", "err");
                      }
                    }}
                    onAddMemory={async (text, kind) => {
                      if (demo) {
                        notify("演示模式下为只读", "err");
                        throw new Error("readonly");
                      }
                      try {
                        await api.addMemory(text, kind);
                        await loadWorkspace(memFilterRef.current);
                        notify("已写入长期记忆", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "写入记忆失败", "err");
                        throw err;
                      }
                    }}
                    onDeleteMemory={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.deleteMemory(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("已归档移除", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "移除记忆失败", "err");
                      }
                    }}
                    onAudit={async () => {
                      if (demo) return notify("演示模式：5 条记忆全部健康", "ok");
                      try {
                        await loadWorkspace(memFilterRef.current);
                        notify("离线体检已完成", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "体检失败", "err");
                      }
                    }}
                  />
                </motion.div>
              )}

              {view === "world" && (
                <motion.div
                  key="view-world"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                  className="h-full w-full"
                >
                  <WorldView
                    entries={stateData?.world || []}
                    onAdd={async payload => {
                      if (demo) {
                        notify("演示模式下为只读", "err");
                        throw new Error("readonly");
                      }
                      try {
                        await api.worldAdd(payload);
                        await loadWorkspace(memFilterRef.current);
                        notify("世界书已添加", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "添加世界书失败", "err");
                        throw err;
                      }
                    }}
                    onDelete={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.worldDelete(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("世界书条目已删除", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "删除条目失败", "err");
                      }
                    }}
                  />
                </motion.div>
              )}

              {view === "kernel" && (
                <motion.div
                  key="view-kernel"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                  className="h-full w-full"
                >
                  <KernelView
                    stateData={stateData}
                    avatarSrc={avatarSrc}
                    clientLocation={clientLocation}
                    onSaveKernel={async payload => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.updateKernel(payload);
                        await loadWorkspace(memFilterRef.current);
                        notify("极简内核已保存", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "保存内核失败", "err");
                      }
                    }}
                    onUploadAvatar={async file => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.uploadAvatar(file);
                        await loadAvatar();
                        notify("头像已更新", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "上传头像失败", "err");
                      }
                    }}
                    onRequestLocation={handleRequestLocation}
                    onOpenSettings={() => setSettingsOpen(true)}
                    onExportZip={handleExportZip}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </main>

          {/* 全局弹窗 */}
          <SettingsModal
            open={settingsOpen}
            demo={demo}
            api={api}
            onClose={() => setSettingsOpen(false)}
            onSaved={() => loadWorkspace(memFilterRef.current)}
            onExitDemo={() => {
              setSettingsOpen(false);
              void handleLogout();
            }}
            onNotify={(m, t) => notify(m, t)}
          />
          <SessionsModal
            open={sessionsOpen}
            demo={demo}
            sessions={stateData?.sessions.items || []}
            currentId={stateData?.sessions.current || "default"}
            onClose={() => setSessionsOpen(false)}
            onNotify={(m, t) => notify(m, t)}
            onCreate={async title => {
              revokeAllPreviewUrls();
              setAttachments([]);
              await api.createSession(title);
              await loadWorkspace(memFilterRef.current);
              setView("chat");
              notify("已开启新会话", "ok");
            }}
            onSelect={async id => {
              revokeAllPreviewUrls();
              setAttachments([]);
              const res = await api.selectSession(id);
              setMessages(toDisplayMessages(res.messages || []));
              await loadWorkspace(memFilterRef.current);
              setView("chat");
            }}
            onDelete={async id => {
              revokeAllPreviewUrls();
              setAttachments([]);
              const res = await api.deleteSession(id);
              setMessages(toDisplayMessages(res.messages || []));
              await loadWorkspace(memFilterRef.current);
              notify("会话已删除", "ok");
            }}
          />
          <SearchModal
            open={searchOpen}
            demo={demo}
            api={api}
            onClose={() => setSearchOpen(false)}
            onNotify={(m, t) => notify(m, t)}
            onJumpSession={async id => {
              revokeAllPreviewUrls();
              setAttachments([]);
              const res = await api.selectSession(id);
              setMessages(toDisplayMessages(res.messages || []));
              await loadWorkspace(memFilterRef.current);
              setView("chat");
            }}
          />
          <FeedbackModal
            open={feedbackOpen}
            onClose={() => setFeedbackOpen(false)}
            onNotify={(m, t) => notify(m, t)}
            onSubmit={async note => {
              if (demo) {
                notify("演示模式下不会写入本地文件", "err");
                throw new Error("readonly");
              }
              const res = await api.feedback(note);
              notify(res.output || "反馈已记录", "ok");
            }}
          />
          <LegacyClaimModal
            open={legacyOpen}
            onClose={() => setLegacyOpen(false)}
            onNotify={(m, t) => notify(m, t)}
            onClaim={async () => {
              await api.claimLegacy();
              await loadWorkspace(memFilterRef.current);
              notify("历史记忆已无损接管", "ok");
            }}
          />
        </div>
      )}

      {/* 顶部轻盈 Toast 胶囊（位于灵动岛下方，永不遮挡底部输入栏与移动端导航） */}
      <AnimatePresence>
        {toast && (
          <motion.div
            key={toast.id}
            initial={{ opacity: 0, y: -8, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.98 }}
            transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
            className="fixed top-16 left-1/2 z-50 -translate-x-1/2"
          >
            <button
              type="button"
              onClick={() => {
                if (toast.tone === "audio") audio.unlock();
                setToast(null);
              }}
              className={`pressable inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs shadow-lg ${
                toast.tone === "err"
                  ? "bg-lotus-deep text-white"
                  : "dynamic-island text-[#f6f3ec]"
              }`}
            >
              {toast.tone === "audio" && <Volume2 className="size-3.5 text-apricot" />}
              <span>{toast.text}</span>
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </MotionConfig>
  );
}

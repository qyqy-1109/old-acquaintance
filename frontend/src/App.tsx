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
import { useMobileKeyboard } from "@/lib/useMobileKeyboard";
import { LIMITS, inferToolFromLabel, toolRunningLabel } from "@/lib/labels";
import { SplashWindow } from "@/components/SplashWindow";
import { DynamicIsland, type IslandStatus } from "@/components/DynamicIsland";
import { FloatingNav, type ViewId } from "@/components/FloatingNav";
import { ChatView, type DisplayMessage } from "@/components/ChatView";
import { MemoryView, type MemoryTab } from "@/components/MemoryView";
import { KernelView } from "@/components/KernelView";
import { AuthEntry } from "@/components/AuthEntry";
import {
  LegacyClaimModal,
  SearchModal,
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
    ts: m.ts,
    role: m.role,
    bubbles: m.role === "assistant" ? splitStoredText(m.content) : [m.content],
  }));
}

const DEMO_STATE: AppStateData = {
  model: "演示对话模型",
  vision_model: "演示视觉模型",
  kernel: {
    name: "沈知微",
    call_user: "",
    user_call_me: "知微",
    core: "25岁成年自由绘本插画师，住在老城西边带北向飘窗的旧公寓里。性格慢热安静、心思极细，对光线、颜色和话里的弦外之音都很敏锐。对外人礼貌克制，熟透了才会露出迷糊和较真的一面。",
    relationship: "细水长流的同频旧识与恋人，习惯在夜深人静时分享一天里细碎的念头，彼此留白却心里有底。",
    life_notes: "作息偏夜猫子，下午一点左右才醒，真正进入画稿状态在晚上九点到凌晨两点。数位板边常放着半杯早已晾凉的凤凰单丛，出门倒垃圾却三天两头忘带钥匙。",
    speech_style: "句式轻缓克制，喜欢留白与简短停顿，少用感叹号轰炸。口癖「嗯」「有点」「算了」「等等」。禁用「加油鸭」「亲爱的」「正能量」等廉价套话。",
    emotional_pattern: "最烦被敷衍催着交差或刚认真说完对方只回「嗯嗯好的」；低落时不爱听大道理，只想把脸埋进枕头歇一会儿，或者听你讲一件毫不相干的小事。",
    principles: [
      "语气平缓有分寸，不抢话不说教，也不用模板化安慰语录。",
      "先接住你话里的具体情绪和细节，不知道怎么帮就安静陪着。",
      "没记住或没核实的事坦白说不清，绝不凭空编造。",
      "只用真实生活口吻相处，不提任何后台或系统概念。",
    ],
    voice_samples: [
      {
        user: "刚下班，地铁上人挤得脚不沾地",
        assistant: "嗯，到家先别看手机了，去洗把冷水脸歇歇。",
      },
      {
        user: "感觉最近干什么都提不起劲，像空转",
        assistant: "那就先停下来空转两天吧，不用急着找原因。@@@我也经常画着画着突然不想动笔，今晚别逼自己了。",
      },
    ],
    greeting: "刚把晾凉的乌龙倒了重泡。你今天忙完了吗？不急的话聊两句。",
    has_avatar: false,
    updated_at: Date.now() / 1000,
  },
  stats: { facts: 3, constraints: 2, missing_vec: 0, session_messages: 2, total_messages: 2 },
  constraints: [
    { id: 1, text: "晚上十一点后少唠叨，早点催我睡觉", kind: "constraint", ts: 1700000000 },
    { id: 2, text: "平时说话自然就好，不用太客气", kind: "constraint", ts: 1700000000 },
  ],
  open_loops: [
    {
      id: 1,
      topic: "周五前给老陈发第三章线稿",
      summary: "先把雨夜巷口那两页跨页的灰蓝底色压稳再发过去",
      due_date: "周五",
      status: "open",
      updated_at: Date.now() / 1000,
    },
  ],
  world: [
    {
      id: 1,
      subject: "北向画室",
      aliases: ["画室", "飘窗"],
      content: "老城西边一间朝北的旧公寓次卧，光线一整天都很稳，长桌角落堆着水彩纸、半杯凉掉的乌龙和改到一半的绘本分镜。",
      updated_at: Date.now() / 1000,
    },
    {
      id: 2,
      subject: "三花猫芝麻",
      aliases: ["芝麻", "三花"],
      content: "楼下院子常来讨冻干的半散养三花猫，下雨天爱蹲在楼道窗台避雨，心情好才肯蹭两下裤脚。",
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
    memory_write: { status: "ok", detail: "本地记录正常 · 5 条回忆" },
    summary: { status: "ok", detail: "对话整理就绪" },
    recall: { status: "ok", detail: "语义检索 · 0 缺索引" },
    tools: { status: "ok", detail: "看图 / 天气 / 位置待命" },
  },
  sessions: {
    current: "demo",
    items: [{ id: "demo", title: "日常", created_at: 0, updated_at: 0, message_count: 2, active: true }],
  },
};

const DEMO_MEMORIES: MemoryItem[] = [
  ...DEMO_STATE.constraints,
  { id: 3, text: "住处阳台朝西，晴天傍晚常有很好看的橘色晚霞", kind: "fact", ts: 1700000001 },
  { id: 4, text: "喝手冲偏浅烘果酸调，不太喝焦苦深烘", kind: "fact", ts: 1700000002 },
  { id: 5, text: "周末喜欢去老街那家桂花拿铁发呆", kind: "fact", ts: 1700000003 },
];

function buildDemoMessages(): DisplayMessage[] {
  const nowSec = Math.floor(Date.now() / 1000);
  return [
    {
      id: "demo-1",
      ts: nowSec - 120,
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
      ts: nowSec - 90,
      role: "assistant",
      bubbles: [
        "哇，风把窗帘吹得微微鼓起来，年糕眯着眼晒着橘金色晚霞，尾巴尖还慢悠悠晃了两下，太可爱了吧。",
        "我顺手看了眼杭州明天的天气，晴转多云，16°C 到 23°C，风也轻轻的。下午很适合去梧桐小馆坐会儿，或者顺路早点带年糕把疫苗打了～",
      ],
      recalled: [{ subject: "年糕", text: "喜欢趴在飘窗晒下午三点的太阳" }],
      tools: [
        { name: "watch_video", ok: true, summary: "看了关键画面：西晒橘色晚霞、橘猫伏在阳台木栏" },
        { name: "get_weather", ok: true, summary: "杭州明日晴转多云 16~23°C，微风适宜外出" },
      ],
    },
  ];
}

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
  const [memoryTabRequest, setMemoryTabRequest] = useState<{ tab: MemoryTab; nonce: number } | null>(null);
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
  const [searchOpen, setSearchOpen] = useState(false);
  const [legacyAvailable, setLegacyAvailable] = useState(false);
  const [legacyOpen, setLegacyOpen] = useState(false);
  const [toast, setToast] = useState<ToastItem | null>(null);
  const { keyboardOpen } = useMobileKeyboard();

  const abortRef = useRef<AbortController | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const islandTimerRef = useRef<number | null>(null);
  const avatarUrlRef = useRef<string>("");
  const previewUrlsRef = useRef<Set<string>>(new Set());
  const memFilterRef = useRef<"" | "fact" | "constraint">("");
  const kernelNameRef = useRef<string>("旧识");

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
        setIslandStatus({ mode: "idle", label: kernelNameRef.current });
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
        onBlocked: () => notify("浏览器拦截了自动播音，轻点此处听她说话", "audio"),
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
      kernelNameRef.current = st.kernel?.name || "旧识";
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
            setLegacyAvailable(Boolean(leg.available));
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

  // 全局 Cmd/Ctrl + K 快捷唤起「翻聊天记录与回忆」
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
    kernelNameRef.current = DEMO_STATE.kernel.name;
    setMessages(buildDemoMessages());
    setMemFilter("");
    memFilterRef.current = "";
    setMemories(DEMO_MEMORIES);
    setView("chat");
    flashIsland({ mode: "idle", label: DEMO_STATE.kernel.name });
  }

  async function handleLogout() {
    abortRef.current?.abort();
    audio.stop();
    revokeAllPreviewUrls();
    setAttachments([]);
    setDraft("");
    setSettingsOpen(false);
    setSearchOpen(false);
    setLegacyAvailable(false);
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
      notify("当前浏览器不支持定位，可在设置里填个默认城市", "err");
      return;
    }
    flashIsland({ mode: "working", label: toolRunningLabel("get_location"), tool: "get_location" });
    navigator.geolocation.getCurrentPosition(
      pos => {
        // 500m 模糊保护隐私，仅驻留内存不落盘
        const lat = Math.round(pos.coords.latitude * 200) / 200;
        const lon = Math.round(pos.coords.longitude * 200) / 200;
        setClientLocation({ lat, lon });
        flashIsland({ mode: "idle", label: kernelNameRef.current });
        notify("已告诉她你大概在哪", "ok");
      },
      () => {
        flashIsland({ mode: "idle", label: kernelNameRef.current });
        notify("没拿到定位，之后会按默认城市看天气", "err");
      },
      { enableHighAccuracy: false, timeout: 8000 },
    );
  }

  async function handleUploadFile(file: File) {
    if (demo) return;
    const isVideo = file.type.startsWith("video/");
    const uploadTool = isVideo ? "watch_video" : "view_image";
    flashIsland({
      mode: "working",
      label: isVideo ? "发视频中…" : "发图片中…",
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
      flashIsland({ mode: "idle", label: kernelNameRef.current });
    } catch (err) {
      flashIsland({ mode: "error", label: "没发出去" }, 2200);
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
        notify(res.output || "操作已完成", "ok");
        await loadWorkspace();
      } catch (err) {
        notify(err instanceof Error ? err.message : "操作失败", "err");
      }
      return;
    }

    const currentAttachments = [...attachments];
    setAttachments([]);

    const nowSec = Math.floor(Date.now() / 1000);
    const userMsgId = `u-${Date.now()}`;
    const userMsg: DisplayMessage = {
      id: userMsgId,
      ts: nowSec,
      role: "user",
      bubbles: [trimmed || "给你看这个"],
      attachments: currentAttachments,
    };
    const botId = `a-${Date.now() + 1}`;
    const botPlaceholder: DisplayMessage = {
      id: botId,
      ts: nowSec,
      role: "assistant",
      bubbles: [""],
      pendingLabel: "正在打字…",
    };

    setMessages(prev => [...prev, userMsg, botPlaceholder]);
    setSending(true);
    flashIsland({ mode: "working", label: "正在打字…" });

    const ac = new AbortController();
    abortRef.current = ac;

    let audioStarted = false;
    let receivedDone = false;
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
            flashIsland({
              mode: "working",
              label: toolRunningLabel("recall_memory"),
              tool: "recall_memory",
            });
          } else if (ev.type === "status") {
            const rawLabel = ev.label || "";
            const explicitTool = (ev as typeof ev & { tool?: string }).tool;
            const toolHint = explicitTool || inferToolFromLabel(rawLabel);
            const naturalLabel = toolRunningLabel(toolHint, rawLabel);
            flashIsland({ mode: "working", label: naturalLabel, tool: toolHint });
            setMessages(prev =>
              prev.map(m => (m.id === botId && !m.bubbles[0] ? { ...m, pendingLabel: naturalLabel } : m)),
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
            receivedDone = true;
            splitter.end();
            if (ev.tools?.length) {
              setMessages(prev =>
                prev.map(m => (m.id === botId ? { ...m, tools: ev.tools } : m)),
              );
            }
            // 流式结束后静默回归 idle，绝不推送「对话已保存」等系统落库提示
            flashIsland({ mode: "idle", label: kernelNameRef.current });
          } else if (ev.type === "audio" && ev.wav_b64 && ttsEnabled) {
            try {
              if (!audioStarted) {
                audioStarted = true;
                audio.reset();
              }
              audio.pushBase64(ev.wav_b64);
            } catch {
              /* 移动端音频播放异常绝不中断文字对话 */
            }
          } else if (ev.type === "audio_end" && audioStarted) {
            try {
              audio.end();
            } catch {
              /* ignore */
            }
          }
        },
        ac.signal,
      );

      // 清除空占位气泡
      setMessages(prev =>
        prev
          .map(m => (m.id === botId ? { ...m, pendingLabel: undefined } : m))
          .filter(m => !(m.id === botId && m.bubbles.every(b => !b.trim()))),
      );

      // 静默同步真实 seq 与时间戳，保留刚收到的 tools / recalled / attachments
      const st = await api.state().catch(() => null);
      if (st) {
        setStateData(st);
        kernelNameRef.current = st.kernel?.name || "旧识";
      }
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
              return { ...m, seq: serverUser.seq, ts: serverUser.ts || m.ts };
            }
            if (m.id === botId && serverBot) {
              return { ...m, seq: serverBot.seq, ts: serverBot.ts || m.ts, pendingLabel: undefined };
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
        flashIsland({ mode: "idle", label: kernelNameRef.current });
      } else if (receivedDone) {
        // 文本回复已完整收到并落库，后续音频或连接尾声波动不误报断线
        splitter.end();
        flashIsland({ mode: "idle", label: kernelNameRef.current });
      } else {
        const msg = err instanceof Error ? err.message : "发送失败";
        flashIsland({ mode: "error", label: "刚刚断线了" }, 2600);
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
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        notify("已复制到剪贴板", "ok");
        return true;
      }
      // 局域网非 HTTPS 下 navigator.clipboard 不可用，降级用隐藏 textarea 复制
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const copied = document.execCommand("copy");
      document.body.removeChild(ta);
      if (!copied) throw new Error("copy failed");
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
      notify(next ? "已开启她的声音" : "已静音", "ok");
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
      notify("数据备份已开始下载", "ok");
    } catch (err) {
      notify(err instanceof Error ? err.message : "导出失败", "err");
    }
  }

  async function handleAudit() {
    if (demo) {
      notify("演示模式：5 条回忆全部健康", "ok");
      return;
    }
    try {
      await loadWorkspace(memFilterRef.current);
      notify("离线体检已完成", "ok");
    } catch (err) {
      notify(err instanceof Error ? err.message : "体检失败", "err");
    }
  }

  async function handleClearChat() {
    if (demo) {
      notify("演示模式下为只读", "err");
      return;
    }
    try {
      revokeAllPreviewUrls();
      setAttachments([]);
      await api.clearChat();
      await loadWorkspace(memFilterRef.current);
      setView("chat");
      notify("已清空聊天记录，可以重新开始聊啦", "ok");
    } catch (err) {
      notify(err instanceof Error ? err.message : "清空失败", "err");
    }
  }

  const handleFinishSplash = useCallback(() => {
    setShowSplash(false);
  }, []);

  const handleOpenWorldFromKernel = useCallback(() => {
    setMemoryTabRequest({ tab: "world", nonce: Date.now() });
    setView("memory");
    if (!demo) void loadMemories(memFilterRef.current);
  }, [demo, loadMemories]);

  const handleSeedWorld = useCallback(async () => {
    if (demo) {
      notify("演示模式已展示示例，正式登录后可载入完整 12 条世界书", "ok");
      return;
    }
    try {
      const res = await api.seedWorld();
      await loadWorkspace(memFilterRef.current);
      notify(
        res.added > 0
          ? `已载入沈知微的 ${res.added} 条生活切片`
          : `她的 ${res.total || 12} 条生活世界都在小本本里了`,
        "ok",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "载入生活世界失败", "err");
    }
  }, [api, demo, loadWorkspace, notify]);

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
        <div className="sunlit-canvas flex h-full w-full items-center justify-center">
          <p className="font-serif text-sm tracking-[0.2em] text-muted">推窗稍候…</p>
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
              请确认本地服务已经启动，或先进入离线演示模式看看「晴日青釉」的界面。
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
        <div className="sunlit-canvas relative h-full w-full overflow-hidden">
          {/* 顶部中央单弹簧灵动岛 */}
          <DynamicIsland
            kernelName={kernelName}
            avatarSrc={avatarSrc}
            status={islandStatus}
            ttsEnabled={ttsEnabled}
            onToggleTts={() => void handleToggleTts()}
            onOpenSearch={() => setSearchOpen(true)}
            onOpenSettings={() => setSettingsOpen(true)}
            onReplaySplash={() => setShowSplash(true)}
          />

          {/* 左侧悬浮液态玻璃 3-Tab 导航胶囊 */}
          <FloatingNav
            active={view}
            loopsCount={stateData?.open_loops.length || 0}
            avatarSrc={avatarSrc}
            kernelName={kernelName}
            hiddenOnMobile={keyboardOpen}
            onSelect={next => {
              setView(next);
              if (next === "memory" && !demo) void loadMemories(memFilterRef.current);
            }}
          />

          {/* 主视图区域（聊天 / 回忆 / 她） */}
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
                    keyboardOpen={keyboardOpen}
                    avatarSrc={avatarSrc}
                    kernelName={kernelName}
                    greeting={stateData?.kernel.greeting || ""}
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
                        notify("已删掉这条消息", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "删除失败", "err");
                      }
                    }}
                    onOpenProfile={() => setView("kernel")}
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
                    requestedTab={memoryTabRequest}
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
                        notify("已记下来啦", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "记下来失败", "err");
                        throw err;
                      }
                    }}
                    onCloseLoop={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.closeLoop(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("办完啦", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "操作失败", "err");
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
                        notify("已记进回忆里", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "记下来失败", "err");
                        throw err;
                      }
                    }}
                    onDeleteMemory={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.deleteMemory(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("已忘掉这条", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "操作失败", "err");
                      }
                    }}
                    onAddWorld={async payload => {
                      if (demo) {
                        notify("演示模式下为只读", "err");
                        throw new Error("readonly");
                      }
                      try {
                        await api.worldAdd(payload);
                        await loadWorkspace(memFilterRef.current);
                        notify("已写进共同小本本", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "添加失败", "err");
                        throw err;
                      }
                    }}
                    onDeleteWorld={async id => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.worldDelete(id);
                        await loadWorkspace(memFilterRef.current);
                        notify("已从本本里删掉", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "删除失败", "err");
                      }
                    }}
                    onSeedWorld={handleSeedWorld}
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
                    demo={demo}
                    ttsEnabled={ttsEnabled}
                    clientLocation={clientLocation}
                    worldEntries={stateData?.world || []}
                    onOpenWorld={handleOpenWorldFromKernel}
                    onSeedWorld={handleSeedWorld}
                    onSaveKernel={async payload => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.updateKernel(payload);
                        await loadWorkspace(memFilterRef.current);
                        notify("她的档案已保存", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "保存失败", "err");
                      }
                    }}
                    onParseCard={async (rawText, mode = "parse") => {
                      if (demo) {
                        notify("演示模式下为只读", "err");
                        throw new Error("readonly");
                      }
                      try {
                        const res = await api.parseKernelCard(rawText, mode);
                        notify(
                          mode === "expand"
                            ? "细化好了，展开细节确认后点保存生效"
                            : "整理好了，预览微调后点保存生效",
                          "ok",
                        );
                        return res;
                      } catch (err) {
                        notify(
                          err instanceof Error
                            ? err.message
                            : mode === "expand"
                            ? "细化人设失败"
                            : "整理人设失败",
                          "err",
                        );
                        throw err;
                      }
                    }}
                    onUploadAvatar={async file => {
                      if (demo) return notify("演示模式下为只读", "err");
                      try {
                        await api.uploadAvatar(file);
                        await loadAvatar();
                        notify("头像已换好", "ok");
                      } catch (err) {
                        notify(err instanceof Error ? err.message : "上传头像失败", "err");
                      }
                    }}
                    onToggleTts={() => void handleToggleTts()}
                    onRequestLocation={handleRequestLocation}
                    onOpenSettings={() => setSettingsOpen(true)}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </main>

          {/* 全局弹窗：二级设置（3 分页）、翻聊天记录、旧数据接管 */}
          <SettingsModal
            open={settingsOpen}
            demo={demo}
            authRequired={Boolean(health?.auth_required)}
            userLabel={userLabel}
            legacyAvailable={legacyAvailable}
            stateData={stateData}
            api={api}
            onClose={() => setSettingsOpen(false)}
            onSaved={() => loadWorkspace(memFilterRef.current)}
            onAudit={handleAudit}
            onExportZip={handleExportZip}
            onClearChat={handleClearChat}
            onSelectArchiveSession={async id => {
              if (demo) return;
              try {
                const res = await api.selectSession(id);
                setMessages(toDisplayMessages(res.messages || []));
                await loadWorkspace(memFilterRef.current);
                notify("已切换到这段聊天主线", "ok");
              } catch (err) {
                notify(err instanceof Error ? err.message : "切换失败", "err");
              }
            }}
            onDeleteArchiveSession={async id => {
              if (demo) return;
              try {
                const res = await api.deleteSession(id);
                setMessages(toDisplayMessages(res.messages || []));
                await loadWorkspace(memFilterRef.current);
                notify("已清理这段旧存档", "ok");
              } catch (err) {
                notify(err instanceof Error ? err.message : "清理失败", "err");
              }
            }}
            onOpenLegacy={() => setLegacyOpen(true)}
            onSubmitFeedback={async note => {
              if (demo) {
                notify("演示模式下不会写入本地文件", "err");
                throw new Error("readonly");
              }
              const res = await api.feedback(note);
              notify(res.output || "反馈已记下来", "ok");
            }}
            onLogout={handleLogout}
            onExitDemo={() => {
              setSettingsOpen(false);
              void handleLogout();
            }}
            onNotify={(m, t) => notify(m, t)}
          />
          <SearchModal
            open={searchOpen}
            demo={demo}
            kernelName={kernelName}
            api={api}
            onClose={() => setSearchOpen(false)}
            onNotify={(m, t) => notify(m, t)}
          />
          <LegacyClaimModal
            open={legacyOpen}
            onClose={() => setLegacyOpen(false)}
            onNotify={(m, t) => notify(m, t)}
            onClaim={async () => {
              await api.claimLegacy();
              setLegacyAvailable(false);
              await loadWorkspace(memFilterRef.current);
              notify("历史回忆已无损接管", "ok");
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
            className="fixed top-[calc(3.75rem+env(safe-area-inset-top))] left-1/2 z-50 max-w-[calc(100vw-2rem)] -translate-x-1/2 md:top-16"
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

export const TEST_KEY_LABELS: Record<string, string> = {
  chat: "主对话模型",
  embedding: "向量模型",
  vision: "视觉模型",
  amap: "高德服务",
  tts: "语音朗读",
};

export function labelTestKey(k: string): string {
  return TEST_KEY_LABELS[k] || k;
}

export const LAYER_LABELS: Record<string, string> = {
  memory_write: "记忆记录",
  summary: "对话整理",
  recall: "回忆检索",
  tools: "感官连接",
};

export const LIMITS = {
  kernelName: 32,
  callUser: 24,
  userCallMe: 24,
  kernelCore: 1000,
  kernelRelationship: 400,
  kernelLifeNotes: 400,
  kernelSpeechStyle: 300,
  kernelEmotionalPattern: 300,
  kernelGreeting: 200,
  kernelPrinciples: 5,
  voiceSamplesMax: 4,
  voiceSampleLine: 160,
  loopTopic: 40,
  loopSummary: 160,
  memoryText: 240,
  worldSubject: 32,
  worldAliases: 120,
  worldContent: 600,
  maxAttachments: 4,
} as const;

export interface ToolCopy {
  running: string;
  done: string;
}

export const TOOL_COPY: Record<string, ToolCopy> = {
  recall_memory: { running: "想起一件事…", done: "想起以前聊过的一件事" },
  world: { running: "想起一件事…", done: "想起一件事" },
  get_weather: { running: "看了眼天气…", done: "顺手看了眼天气" },
  get_location: { running: "看了眼你那边在哪…", done: "确认了一下你那边在哪" },
  search_places: { running: "看了眼附近的好去处…", done: "翻了翻附近的好去处" },
  view_image: { running: "端详这张图…", done: "看了看你发的图" },
  watch_video: { running: "在看你发的视频…", done: "看完了这段视频" },
};

export function inferToolFromLabel(label: string): string {
  const text = String(label || "");
  if (text.includes("天气")) return "get_weather";
  if (text.includes("视频")) return "watch_video";
  if (text.includes("图")) return "view_image";
  if (text.includes("附近") || text.includes("好去处") || text.includes("地点")) return "search_places";
  if (text.includes("位置") || text.includes("在哪")) return "get_location";
  return "recall_memory";
}

export function toolRunningLabel(tool?: string, fallback?: string): string {
  if (tool && TOOL_COPY[tool]) return TOOL_COPY[tool].running;
  const inferred = inferToolFromLabel(fallback || "");
  if (TOOL_COPY[inferred] && fallback) {
    if (
      fallback.includes("天气") ||
      fallback.includes("视频") ||
      fallback.includes("图") ||
      fallback.includes("位置") ||
      fallback.includes("地点") ||
      fallback.includes("记忆") ||
      fallback.includes("世界")
    ) {
      return TOOL_COPY[inferred].running;
    }
  }
  return fallback || "正在打字…";
}

export function toolDoneLabel(tool: string, subject?: string, summary?: string): string {
  if (tool === "world") {
    const clean = (subject || "").trim();
    return clean ? `想起关于「${clean}」的事` : "想起以前聊过的一件事";
  }
  if (tool === "recall_memory") {
    const s = (summary || "").trim();
    if (s && (s.includes("没翻到") || s.includes("0 · 记忆 0 · 聊天记录 0"))) {
      return "试着回忆了一下";
    }
  }
  return TOOL_COPY[tool]?.done || "顺手查了一下";
}

export function timeOfDayGreeting(name?: string): string {
  const h = new Date().getHours();
  if (h >= 5 && h < 10) return "早安，睡得好吗？今天也慢慢来。";
  if (h >= 10 && h < 14) return "中午啦，别只顾着忙，记得好好吃饭。";
  if (h >= 14 && h < 18) return "下午好呀，累了就靠过来歇一会儿。";
  if (h >= 18 && h < 22) return "忙完一天了吧，来跟我说说今天发生了什么。";
  return `${name ? `${name}还在等你呢，` : ""}夜深了，还没睡就陪我聊两句吧。`;
}

export const STARTER_PROMPTS = [
  "今天有点累",
  "猜猜我刚吃了什么",
  "陪我聊会儿天吧",
] as const;

export function shouldShowTimeDivider(prevTs?: number, currTs?: number): boolean {
  if (!currTs || currTs <= 0) return false;
  if (!prevTs || prevTs <= 0) return true;
  if (currTs - prevTs > 15 * 60) return true;
  const prevDate = new Date(prevTs * 1000);
  const currDate = new Date(currTs * 1000);
  return (
    prevDate.getFullYear() !== currDate.getFullYear() ||
    prevDate.getMonth() !== currDate.getMonth() ||
    prevDate.getDate() !== currDate.getDate()
  );
}

export function formatChatTimestamp(tsSeconds: number, now: Date = new Date()): string {
  const d = new Date(tsSeconds * 1000);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const hm = `${hh}:${mm}`;

  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startOfMsg = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfToday - startOfMsg) / 86_400_000);

  if (diffDays === 0) return `今天 ${hm}`;
  if (diffDays === 1) return `昨天 ${hm}`;
  if (d.getFullYear() === now.getFullYear()) {
    return `${d.getMonth() + 1}月${d.getDate()}日 ${hm}`;
  }
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${hm}`;
}

export const KERNEL_EXPAND_HINTS = [
  "让沈知微多一点毒舌吐槽，少一点慢热，熟悉之后会顺手接梗",
  "把她的职业改成在老街开独立书店的慢热老板娘，雨天爱煮陈皮红豆沙",
  "嘴硬心软的社区宠物医院助理，怕打雷但很护短，下班爱买五块毛豆",
  "28岁二手唱片店老板，松弛毒舌爱听老摇滚，下雨天心情会突然变软",
] as const;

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
  memory_write: "记忆写入",
  summary: "对话摘要",
  recall: "按需召回",
  tools: "感官工具",
};

export const LIMITS = {
  kernelName: 32,
  kernelCore: 300,
  kernelPrinciples: 5,
  loopTopic: 40,
  loopSummary: 160,
  memoryText: 240,
  worldSubject: 32,
  worldAliases: 120,
  worldContent: 600,
  maxAttachments: 4,
} as const;

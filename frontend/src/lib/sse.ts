import { createParser } from "eventsource-parser";

export interface StreamEvent {
  type: "meta" | "status" | "tool_trace" | "delta" | "bubble_break" | "done" | "error" | "audio" | "audio_end";
  text?: string;
  label?: string;
  message?: string;
  wav_b64?: string;
  recalled?: Array<{ kind?: string; subject?: string; text?: string }>;
  items?: Array<{ name: string; ok: boolean; elapsed_ms?: number; summary?: string }>;
  tools?: Array<{ name: string; ok: boolean; elapsed_ms?: number; summary?: string }>;
  timing?: { prepare_ms?: number; first_token_ms?: number | null; stream_ms?: number };
}

export async function readEvents(
  response: Response,
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (!response) throw new Error("浏览器未收到回复响应，请重试。");
  let complete = false;
  let failure = "";

  const parser = createParser({
    onEvent(message) {
      let event: StreamEvent;
      try {
        const parsed = JSON.parse(message?.data ?? "");
        if (!parsed || typeof parsed !== "object") return;
        event = parsed as StreamEvent;
      } catch {
        throw new Error("回复数据无法解析，请重试。");
      }
      if (event.type === "done") complete = true;
      if (event.type === "error") failure = event.message || "回复生成失败，请稍后重试。";
      onEvent(event);
    },
  });

  // 兼容少数移动端 WebView / 浏览器不提供 ReadableStream.getReader 的情况：降级整包读取
  if (!response.body || typeof response.body.getReader !== "function") {
    if (typeof response.text === "function") {
      const fullText = await response.text();
      if (signal?.aborted) throw new DOMException("Request aborted", "AbortError");
      parser.feed(fullText);
      if (failure) throw new Error(failure);
      if (!complete) throw new Error("回复连接已中断，已收到的内容保留在对话中。");
      return;
    }
    throw new Error("浏览器未提供流式回复，请刷新后重试。");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  try {
    while (true) {
      if (signal?.aborted) throw new DOMException("Request aborted", "AbortError");
      const chunk = await reader.read();
      if (!chunk || chunk.done) break;
      if (chunk.value) {
        parser.feed(decoder.decode(chunk.value, { stream: true }));
      }
    }
    parser.feed(decoder.decode());
    if (failure) throw new Error(failure);
    if (!complete) throw new Error("回复连接已中断，已收到的内容保留在对话中。");
  } finally {
    try {
      await Promise.resolve(reader.cancel?.()).catch(() => {});
    } catch {
      /* ignore */
    }
    try {
      reader.releaseLock?.();
    } catch {
      /* ignore */
    }
  }
}

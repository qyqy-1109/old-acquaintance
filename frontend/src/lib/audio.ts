/** 流式 MP3 播放器：MSE 边收边播 + Blob 兜底（全面容错，绝不向对话流抛异常）。 */

const MIME = "audio/mpeg";

function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function safePlay(el: HTMLAudioElement | null, onBlocked?: () => void) {
  if (!el || typeof el.play !== "function") return;
  try {
    const ret = el.play();
    if (ret && typeof ret.catch === "function") {
      ret.catch(() => onBlocked?.());
    }
  } catch {
    onBlocked?.();
  }
}

export class AudioPlayer {
  private audio: HTMLAudioElement | null = null;
  private url: string | null = null;
  private source: MediaSource | null = null;
  private buffer: SourceBuffer | null = null;
  private queue: Uint8Array[] = [];
  private chunks: Uint8Array[] = [];
  private ended = false;
  private useFallback = false;
  private onBlocked: () => void;

  constructor({ onBlocked = () => {} } = {}) {
    this.onBlocked = onBlocked;
  }

  reset() {
    this.stop();
    this.queue = [];
    this.chunks = [];
    this.ended = false;
    const msCtor = (globalThis as { MediaSource?: typeof MediaSource }).MediaSource;
    const mseSupported =
      typeof msCtor === "function" &&
      typeof msCtor.isTypeSupported === "function" &&
      msCtor.isTypeSupported(MIME);
    this.useFallback = !mseSupported;
    if (!this.useFallback) {
      try {
        this.source = new msCtor!();
        this.url = URL.createObjectURL(this.source);
        this.audio = new Audio(this.url);
        this.source.addEventListener("sourceopen", () => {
          try {
            if (!this.source) return;
            this.buffer = this.source.addSourceBuffer(MIME);
            this.buffer.addEventListener("updateend", () => this.pump());
            this.pump();
          } catch {
            this.switchToFallback();
          }
        });
        safePlay(this.audio, this.onBlocked);
      } catch {
        this.switchToFallback();
      }
    }
  }

  pushBase64(b64: string) {
    if (!b64) return;
    let bytes: Uint8Array;
    try {
      bytes = b64ToBytes(b64);
    } catch {
      return;
    }
    this.chunks.push(bytes);
    if (this.useFallback) return;
    this.queue.push(bytes);
    this.pump();
  }

  end() {
    this.ended = true;
    if (this.useFallback) {
      this.playFallback();
    } else {
      this.pump();
    }
  }

  unlock() {
    safePlay(this.audio);
  }

  stop() {
    if (this.audio) {
      try {
        this.audio.pause();
      } catch {
        /* ignore */
      }
      this.audio = null;
    }
    if (this.url) {
      try {
        URL.revokeObjectURL(this.url);
      } catch {
        /* ignore */
      }
      this.url = null;
    }
    this.source = null;
    this.buffer = null;
    this.queue = [];
  }

  private pump() {
    if (!this.buffer || this.buffer.updating) return;
    const next = this.queue.shift();
    if (next) {
      try {
        this.buffer.appendBuffer(next as unknown as BufferSource);
      } catch {
        this.switchToFallback();
      }
      return;
    }
    if (this.ended && this.source && this.source.readyState === "open") {
      try {
        this.source.endOfStream();
      } catch {
        /* ignore */
      }
    }
  }

  private switchToFallback() {
    this.useFallback = true;
    this.source = null;
    this.buffer = null;
    if (this.ended) this.playFallback();
  }

  private playFallback() {
    if (!this.chunks.length) return;
    try {
      if (this.url) URL.revokeObjectURL(this.url);
      const blob = new Blob(this.chunks as unknown as BlobPart[], { type: MIME });
      this.url = URL.createObjectURL(blob);
      this.audio = new Audio(this.url);
      safePlay(this.audio, this.onBlocked);
    } catch {
      /* ignore */
    }
  }
}

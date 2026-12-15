/** 流式 MP3 播放器：MSE 边收边播 + Blob 兜底。 */

const MIME = "audio/mpeg";

function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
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
    this.useFallback = !("MediaSource" in globalThis && MediaSource.isTypeSupported(MIME));
    if (!this.useFallback) {
      try {
        this.source = new MediaSource();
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
        this.audio.play().catch(() => this.onBlocked());
      } catch {
        this.switchToFallback();
      }
    }
  }

  pushBase64(b64: string) {
    const bytes = b64ToBytes(b64);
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
    this.audio?.play().catch(() => {});
  }

  stop() {
    if (this.audio) {
      this.audio.pause();
      this.audio = null;
    }
    if (this.url) {
      URL.revokeObjectURL(this.url);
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
    if (this.url) URL.revokeObjectURL(this.url);
    const blob = new Blob(this.chunks as unknown as BlobPart[], { type: MIME });
    this.url = URL.createObjectURL(blob);
    this.audio = new Audio(this.url);
    this.audio.play().catch(() => this.onBlocked());
  }
}

export const MARK = "@@@";
const MAX_MESSAGES = 3;

export interface BubbleSplitterOptions {
  onMessage?: (text: string, index: number) => void;
  max?: number;
  mark?: string;
}

export class BubbleSplitter {
  onMessage: (text: string, index: number) => void;
  max: number;
  mark: string;
  segments: string[] = [];
  slot = -1;
  buffer = "";
  private sent = { index: -1, text: "" };

  constructor({ onMessage, max = MAX_MESSAGES, mark = MARK }: BubbleSplitterOptions = {}) {
    this.onMessage = onMessage || (() => {});
    this.max = Math.max(1, Number(max) || MAX_MESSAGES);
    this.mark = mark;
  }

  push(text: string) {
    if (text) this.buffer += text;
    while (this.buffer) {
      const newline = this.buffer.indexOf("\n");
      const marker = this.mark ? this.buffer.indexOf(this.mark) : -1;
      if (marker >= 0 && (newline < 0 || marker < newline)) {
        this.commit(this.buffer.slice(0, marker));
        this.buffer = this.buffer.slice(marker + this.mark.length);
        this.slot = -1;
      } else if (newline >= 0) {
        const line = this.buffer.slice(0, newline);
        this.buffer = this.buffer.slice(newline + 1).replace(/^\s+/, "");
        this.commit(line);
      } else {
        break;
      }
    }
    this.tail();
  }

  breakBubble() {
    if (this.buffer) this.commit(this.buffer);
    this.buffer = "";
    this.slot = -1;
  }

  end() {
    if (this.buffer) this.commit(this.buffer);
    this.buffer = "";
    this.tail();
  }

  private target() {
    if (this.slot >= 0) return this.slot;
    return Math.min(this.segments.length, this.max - 1);
  }

  private commit(raw: string) {
    const line = String(raw).trim();
    if (!line) return;
    const at = this.target();
    const body = this.segments[at] || "";
    this.segments[at] = body ? `${body}\n${line}` : line;
    this.slot = at;
    this.emit(this.segments[at], at);
  }

  private tail() {
    let tail = this.buffer.trim();
    for (let len = Math.min(this.mark.length - 1, tail.length); len > 0; len--) {
      if (tail.endsWith(this.mark.slice(0, len))) {
        tail = tail.slice(0, -len).trimEnd();
        break;
      }
    }
    const at = this.target();
    const body = this.segments[at] || "";
    const live = tail ? (body ? `${body}\n${tail}` : tail) : body;
    if (live) this.emit(live, at);
  }

  private emit(text: string, index: number) {
    const clean = String(text).trim();
    if (!clean) return;
    if (this.sent.index === index && this.sent.text === clean) return;
    this.sent = { index, text: clean };
    this.onMessage(clean, index);
  }
}

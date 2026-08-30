/**
 * Deterministic mock of the browser `WebSocket` API for tests (Phase
 * 6 Step 3). jsdom does not implement `WebSocket` at all, and even a
 * real implementation would make tests depend on an external server
 * -- this lets `useSimulationStream`/`SimulationPanel` tests drive
 * open/message/error/close events explicitly and synchronously,
 * without a real socket or timers.
 *
 * Usage: `vi.stubGlobal("WebSocket", MockWebSocket)`, then use
 * `MockWebSocket.instances` to reach into the most recently
 * constructed instance and call `.emitOpen()`/`.emitMessage(data)`/
 * `.emitError()`/`.emitClose(code, reason)` on it.
 */
export class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;

  static instances: MockWebSocket[] = [];

  readonly url: string;
  readyState = MockWebSocket.CONNECTING;
  sent: string[] = [];

  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  send(data: string): void {
    if (this.readyState !== MockWebSocket.OPEN) {
      throw new DOMException("WebSocket is not open", "InvalidStateError");
    }
    this.sent.push(data);
  }

  close(code = 1000, reason = ""): void {
    if (this.readyState === MockWebSocket.CLOSED) return;
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close", { code, reason, wasClean: true }));
  }

  emitOpen(): void {
    this.readyState = MockWebSocket.OPEN;
    this.onopen?.(new Event("open"));
  }

  emitMessage(data: unknown): void {
    const payload = typeof data === "string" ? data : JSON.stringify(data);
    this.onmessage?.(new MessageEvent("message", { data: payload }));
  }

  emitError(): void {
    this.onerror?.(new Event("error"));
  }

  emitClose(code: number, reason = "", wasClean = code === 1000): void {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close", { code, reason, wasClean }));
  }

  static reset(): void {
    MockWebSocket.instances = [];
  }

  static latest(): MockWebSocket {
    const instance = MockWebSocket.instances[MockWebSocket.instances.length - 1];
    if (!instance) throw new Error("no MockWebSocket instance has been constructed yet");
    return instance;
  }
}

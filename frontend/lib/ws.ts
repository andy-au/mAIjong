import { useGame } from "@/store/gameStore";
import type { ServerMessage } from "./protocol";
import { wsUrl } from "./api";

/** WebSocket with automatic reconnection and keep-alive pings. */
export class GameSocket {
  private ws: WebSocket | null = null;
  private closed = false;
  private lastMessage = 0;
  private sentAt = 0;
  private measure() {
    this.sentAt = performance.now();
    this.send({ type: "PING" });
  }
  private retries = 0;
  private ping: ReturnType<typeof setInterval> | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly wake = () => {
    if (this.closed || document.hidden || this.ws?.readyState === WebSocket.CONNECTING) return;
    if (this.ws?.readyState === WebSocket.OPEN && Date.now() - this.lastMessage < 35000) {
      this.send({ type: "PING" });
      return;
    }
    if (this.ping) clearInterval(this.ping);
    this.ws?.close();
    this.connect();
  };

  constructor(private roomId: string, private token: string | null) {}

  connect() {
    if (this.closed) return;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    if (typeof window !== "undefined") {
      window.removeEventListener("online", this.wake);
      window.addEventListener("online", this.wake);
      document.removeEventListener("visibilitychange", this.wake);
      document.addEventListener("visibilitychange", this.wake);
    }
    const store = useGame.getState();
    store.setStatus(this.retries ? "reconnecting" : "connecting");
    // batch=1: the server packs each burst of messages into one BATCH frame (SPEC P11-7)
    const q = this.token ? `?token=${encodeURIComponent(this.token)}&batch=1` : "?batch=1";
    const ws = new WebSocket(`${wsUrl()}/ws/game/${this.roomId}${q}`);
    this.ws = ws;
    ws.onopen = () => {
      if (this.closed || this.ws !== ws) return;
      this.lastMessage = Date.now();
      this.retries = 0;
      useGame.getState().setStatus("open");
      useGame.getState().setSender((m) => this.send(m));
      if (this.token) this.measure();
      this.ping = setInterval(() => {
        if (Date.now() - this.lastMessage > 35000) ws.close();
        else if (this.token) this.measure();
      }, 15000);
    };
    ws.onmessage = (e) => {
      if (this.closed || this.ws !== ws) return;
      this.lastMessage = Date.now();
      let frame: ServerMessage;
      try {
        frame = JSON.parse(e.data) as ServerMessage;
      } catch {
        return; // ignore malformed frame
      }
      const handle = useGame.getState().handle;
      for (const msg of unpackFrame(frame)) {
        if (msg.type === "PONG" && this.sentAt) {
          useGame.setState({latency:Math.round(performance.now()-this.sentAt)});
          this.sentAt = 0;
        }
        handle(msg);
        if (msg.type === "REMOVED" || (msg.type === "ROOM_STATE" && msg.payload.disbanded)) {
          this.retire();
          return;
        }
      }
    };
    ws.onclose = (e) => {
      if (this.closed || this.ws !== ws) return;
      if (this.ping) clearInterval(this.ping);
      useGame.getState().setSender(null);
      if (e.code === 4403) return this.retire();
      if (this.closed || e.code >= 4400) {
        useGame.getState().setStatus("closed");
        return;
      }
      this.retries += 1;
      useGame.getState().setStatus("reconnecting");
      if (this.retryTimer) clearTimeout(this.retryTimer);
      this.retryTimer = setTimeout(() => this.connect(), Math.min(10_000, 500 * 2 ** this.retries));
    };
  }

  send(msg: object) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg));
  }

  private retire() {
    try {
      localStorage.removeItem("maijong.ticket."+this.roomId);
      localStorage.removeItem("maijong.pending."+this.roomId);
    } catch {}
    this.close();
    useGame.getState().setSender(null);
    useGame.getState().setStatus("closed");
  }

  close() {
    this.closed = true;
    if (this.ping) clearInterval(this.ping);
    if (this.retryTimer) clearTimeout(this.retryTimer);
    if (typeof window !== "undefined") {
      window.removeEventListener("online", this.wake);
      document.removeEventListener("visibilitychange", this.wake);
    }
    this.ws?.close();
  }
}

/** A BATCH frame carries several server messages in order; anything else is one message. */
export function unpackFrame(frame: ServerMessage): ServerMessage[] {
  if (frame.type === "BATCH") {
    const messages = (frame.payload as { messages?: ServerMessage[] } | undefined)?.messages;
    return Array.isArray(messages) ? messages : [];
  }
  return [frame];
}

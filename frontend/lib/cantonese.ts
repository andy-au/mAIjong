import pack from "./cantonese-pack.json";

const clips: Record<string, number[]> = pack.clips;
type Call = { key: string; expires: number };
let enabled: boolean | undefined;
let report: ((message: string) => void) | undefined;
let context: AudioContext | undefined;
let buffer: AudioBuffer | undefined;
let fetching: Promise<ArrayBuffer> | undefined;
let decoding: Promise<void> | undefined;
let source: AudioBufferSourceNode | undefined;
let media: HTMLAudioElement | undefined;
let fallback = false;
let blocked = false;
let pending: Call | undefined;
let playing = false;
let generation = 0;
let timer: number | undefined;
const ready = "固定廣東話錄音";
const tap = "請點按畫面，啟動報牌聲音。";

export function callsEnabled() {
  if (enabled !== undefined) return enabled;
  try { return localStorage.getItem("quelong.calls") === "on"; } catch { return false; }
}

// One compact, versioned download. Decode once; later calls start from RAM.
function loadPack() {
  if (!fetching) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    fetching = fetch(pack.src, {signal: controller.signal}).then(response => {
      if (!response.ok) throw new Error("Call pack unavailable");
      return response.arrayBuffer();
    }).catch(error => { fetching = undefined; throw error; })
      .finally(() => window.clearTimeout(timeout));
  }
  return fetching;
}

async function prepare() {
  try {
    const data = await loadPack();
    if (context && !buffer && !fallback) {
      const ctx = context;
      decoding ??= ctx.decodeAudioData(data.slice(0)).then(decoded => { buffer = decoded; })
        .catch(() => { fallback = true; }).finally(() => { decoding = undefined; });
      await decoding;
    }
    if (callsEnabled()) report?.(blocked ? tap : ready);
    drain();
  } catch {
    report?.("報牌錄音載入失敗，請檢查網絡後點按畫面重試。");
  }
}

function activate() {
  if (!callsEnabled() || document.hidden) return;
  blocked = false;
  if (!context && !fallback) {
    try {
      const Constructor = window.AudioContext ?? (window as unknown as {webkitAudioContext?: typeof AudioContext}).webkitAudioContext;
      if (!Constructor) fallback = true;
      else context = new Constructor();
    } catch { fallback = true; }
  }
  if (context && !fallback && context.state !== "running") {
    void context.resume().then(() => { void prepare(); }).catch(() => {
      fallback = true;
      void prepare();
    });
  }
  void prepare();
}

export function watchCalls(onStatus: (message: string) => void) {
  report = onStatus;
  const visibility = () => {
    if (document.hidden) stopCalls();
    else activate();
  };
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pointerdown", activate);
  window.addEventListener("keydown", activate);
  window.addEventListener("pageshow", visibility);
  report("報牌錄音預載中…");
  void prepare();
  return () => {
    document.removeEventListener("visibilitychange", visibility);
    window.removeEventListener("pointerdown", activate);
    window.removeEventListener("keydown", activate);
    window.removeEventListener("pageshow", visibility);
    stopCalls();
    report = undefined;
  };
}

function release() {
  window.clearTimeout(timer);
  if (source) {
    source.onended = null;
    try { source.stop(); } catch { /* Already ended. */ }
    source.disconnect();
    source = undefined;
  }
  if (media) {
    media.onplaying = media.onended = media.onerror = null;
    media.pause();
  }
  playing = false;
}

export function stopCalls() {
  pending = undefined;
  generation++;
  release();
}

export function setCalls(on: boolean) {
  enabled = on;
  try { localStorage.setItem("quelong.calls", on ? "on" : "off"); } catch { /* Session only. */ }
  if (on) { activate(); announce("DISCARD", 0); }
  else stopCalls();
}

function drain() {
  if (playing || blocked || !pending || !callsEnabled() || document.hidden) return;
  if (pending.expires <= Date.now()) { pending = undefined; return; }
  if (!fallback && (!buffer || context?.state !== "running")) return;
  const call = pending;
  pending = undefined;
  const [offset, duration] = clips[call.key];
  const id = ++generation;
  playing = true;
  const finish = () => {
    if (generation !== id) return;
    release();
    drain();
  };
  try {
    if (!fallback && context && buffer) {
      source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      source.onended = finish;
      source.start(0, offset, duration);
      timer = window.setTimeout(finish, duration * 1000 + 500);
    } else {
      // Web Audio can be denied by privacy settings. Fixed media playback is
      // still available in many of those browsers and uses the same recording.
      media ??= new Audio(pack.src);
      media.preload = "auto";
      media.currentTime = offset;
      media.onplaying = () => {
        if (generation === id) timer = window.setTimeout(finish, duration * 1000);
      };
      media.onended = finish;
      media.onerror = () => { report?.("無法播放報牌錄音，請點按畫面重試。"); finish(); };
      void media.play().catch(() => {
        if (generation !== id) return;
        release();
        blocked = true;
        if (!pending && call.expires > Date.now()) pending = call;
        report?.(tap);
      });
    }
  } catch {
    release();
    blocked = true;
    report?.(tap);
  }
}

export function announce(kind: string, tile?: number) {
  if (typeof window === "undefined" || !callsEnabled() || document.hidden) return;
  const key = kind === "DISCARD" && Number.isInteger(tile) ? String(tile) : kind;
  if (!Object.hasOwn(clips, key)) return;
  // Finish the current word; keep only the freshest waiting call, never a
  // backlog of tiles that have already left the table.
  pending = {key, expires: Date.now() + 2000};
  activate();
  drain();
}

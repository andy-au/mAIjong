import { NUMERALS } from "./tiles";

const spokenSuits = ["萬", "索", "同"];
const calls: Record<string,string> = {
  PON:"碰", CHI:"鞝", KONG:"槓", HU:"食滸", TSUMO:"自摸", FLOWER:"補花", TING:"聽牌",
};
const honors = ["東風","南風","西風","北風","紅中","發財","白板"];
let enabled: boolean | undefined;
let voice: SpeechSynthesisVoice | undefined;
let speech: SpeechSynthesisUtterance | undefined;
type Call = { phrase: string; expires: number; retried: boolean };
let pending: Call | undefined;
let cooldown: number | undefined;
let blocked = false;
let report: ((message: string) => void) | undefined;
let timer: number | undefined;

export function callsEnabled() {
  if (enabled !== undefined) return enabled;
  try { return localStorage.getItem("quelong.calls") === "on"; } catch { return false; }
}

// Keep the same system voice even if the browser later reorders its voice list.
function findVoice() {
  try {
  const voices = window.speechSynthesis?.getVoices().filter(v =>
    /^(yue|zh[-_]HK|zh[-_]Hant[-_]HK)(?:[-_]|$)/i.test(v.lang)) ?? [];
  return voices.find(v => v.voiceURI === voice?.voiceURI && v.name === voice?.name)
    ?? voices.find(v => v.localService && v.default)
    ?? voices.find(v => v.localService) ?? voices[0];
  } catch { return undefined; }
}

const missing = "找不到系統粵語，請在裝置設定加入廣東話語音。";
const retryMessage = "報牌暫停，請按試聽重新啟動。";

export function watchCalls(onStatus: (message: string) => void) {
  report = onStatus;
  const synth = window.speechSynthesis;
  const refresh = () => {
    voice = findVoice();
    report?.(!voice || !window.SpeechSynthesisUtterance ? missing :
      blocked ? retryMessage : voice.name);
    if (voice) drain();
  };
  const resume = () => {
    if (!callsEnabled() || document.hidden) return;
    if (synth?.paused) synth.resume();
    if (!voice || blocked) refresh();
  };
  const visibility = () => {
    if (document.hidden) {
      stopCalls();
    } else {
      refresh();
      resume();
    }
  };
  try { synth?.addEventListener("voiceschanged", refresh); } catch {}
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pointerdown", resume);
  window.addEventListener("keydown", resume);
  window.addEventListener("pageshow", visibility);
  refresh();
  return () => {
    try { synth?.removeEventListener("voiceschanged", refresh); } catch {}
    document.removeEventListener("visibilitychange", visibility);
    window.removeEventListener("pointerdown", resume);
    window.removeEventListener("keydown", resume);
    window.removeEventListener("pageshow", visibility);
    stopCalls();
    report = undefined;
    voice = undefined;
  };
}

function release(cancel: boolean) {
  window.clearTimeout(timer);
  if (!speech) return;
  speech.onstart = speech.onerror = speech.onend = null;
  speech = undefined;
  if (cancel) { try { window.speechSynthesis?.cancel(); } catch {} }
}

export function stopCalls() {
  pending = undefined;
  blocked = false;
  window.clearTimeout(cooldown);
  cooldown = undefined;
  release(true);
}

export function setCalls(on: boolean) {
  enabled = on;
  try { localStorage.setItem("quelong.calls", on ? "on" : "off"); } catch { /* session only */ }
  if (on) announce("DISCARD",0);
  else stopCalls();
}

// Keep only the most recent waiting call. Never cancel a healthy utterance to
// start another in the same event loop turn.
function speak(phrase: string) {
  if (document.hidden) return;
  pending = {phrase, expires: Date.now() + 2000, retried: false};
  drain();
}

function scheduleNext(delay: number) {
  cooldown = window.setTimeout(() => {
    cooldown = undefined;
    drain();
  }, delay);
}

function drain() {
  if (speech || cooldown !== undefined || !pending || !callsEnabled() || document.hidden) return;
  const call = pending;
  if (call.expires <= Date.now()) {
    pending = undefined;
    return;
  }
  const synth = window.speechSynthesis;
  voice ??= findVoice();
  if (!voice || !synth || !window.SpeechSynthesisUtterance) {
    report?.(missing);
    return;
  }
  pending = undefined;
  const utterance = new SpeechSynthesisUtterance(call.phrase);
  speech = utterance;
  utterance.lang = voice.lang;
  utterance.voice = voice;
  utterance.rate = 1.1;
  let started = false;
  const recover = (needsGesture = false) => {
    if (speech !== utterance) return;
    release(true);
    voice = findVoice();
    blocked = needsGesture || call.retried || started;
    if (blocked) report?.(retryMessage);
    // Never repeat a call that already started, or retry over a newer discard.
    if (!pending && !started && !call.retried) pending = {...call, retried:true};
    if (!needsGesture) scheduleNext(120);
  };
  utterance.onstart = () => {
    if (speech !== utterance) return;
    started = true;
    blocked = false;
    report?.(utterance.voice?.name ?? "");
    window.clearTimeout(timer);
    // A suspended engine can emit start without ever sending end.
    timer = window.setTimeout(recover, 1800);
  };
  utterance.onerror = event => recover(event.error === "not-allowed");
  utterance.onend = () => {
    if (speech !== utterance) return;
    release(false);
    scheduleNext(30);
  };
  timer = window.setTimeout(recover, 1000);
  try {
    if (synth.paused) synth.resume();
    synth.speak(utterance);
  } catch { recover(); }
}

export function announce(kind: string, tile?: number) {
  if (typeof window === "undefined" || !callsEnabled()) return;
  if (kind === "DISCARD" && tile != null && tile >= 0 && tile < 34) {
    speak(tile < 27 ? NUMERALS[tile%9] + spokenSuits[Math.floor(tile / 9)] : honors[tile-27]);
  } else if (Object.hasOwn(calls,kind)) {
    speak(calls[kind]);
  }
}

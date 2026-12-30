import { NUMERALS } from "./tiles";

const spokenSuits = ["萬", "索", "筒"];
const calls: Record<string,string> = {
  PON:"碰", CHI:"上", KONG:"槓", HU:"食滸", TSUMO:"自摸", FLOWER:"補花", TING:"聽牌",
};
const honors = ["東風","南風","西風","北風","紅中","發財","白板"];
let enabled: boolean | undefined;
let voice: SpeechSynthesisVoice | undefined;
let speech: SpeechSynthesisUtterance | undefined;
let pending: string | undefined;
let report: ((message: string) => void) | undefined;
let timer: number | undefined;

export function callsEnabled() {
  if (enabled !== undefined) return enabled;
  try { return localStorage.getItem("quelong.calls") === "on"; } catch { return false; }
}

// Keep the same system voice even if the browser later reorders its voice list.
function findVoice() {
  const voices = window.speechSynthesis?.getVoices().filter(v =>
    /^(yue|zh[-_]HK|zh[-_]Hant[-_]HK)(?:[-_]|$)/i.test(v.lang)) ?? [];
  return voices.find(v => v.voiceURI === voice?.voiceURI && v.name === voice?.name)
    ?? voices.find(v => v.localService && v.default)
    ?? voices.find(v => v.localService) ?? voices[0];
}

export function watchCalls(onStatus: (message: string) => void) {
  report = onStatus;
  const synth = window.speechSynthesis;
  const refresh = () => {
    voice = findVoice();
    if (!voice || !window.SpeechSynthesisUtterance) {
      report?.("找不到系統粵語，請在裝置設定加入廣東話語音。");
      return;
    }
    report?.(voice.name);
    if (pending && callsEnabled()) speak(pending);
  };
  const resume = () => {
    if (callsEnabled() && synth?.paused) synth.resume();
  };
  synth?.addEventListener("voiceschanged", refresh);
  window.addEventListener("pointerdown", resume);
  window.addEventListener("pageshow", resume);
  refresh();
  return () => {
    synth?.removeEventListener("voiceschanged", refresh);
    window.removeEventListener("pointerdown", resume);
    window.removeEventListener("pageshow", resume);
    stopCalls();
    report = undefined;
    voice = undefined;
  };
}

export function stopCalls() {
  pending = undefined;
  window.clearTimeout(timer);
  if (!speech) return;
  speech.onstart = speech.onerror = speech.onend = null;
  speech = undefined;
  window.speechSynthesis?.cancel();
}

export function setCalls(on: boolean) {
  enabled = on;
  try { localStorage.setItem("quelong.calls", on ? "on" : "off"); } catch { /* session only */ }
  if (on) announce("DISCARD",0);
  else stopCalls();
}

function speak(phrase: string) {
  stopCalls();
  const synth = window.speechSynthesis;
  const failed = () => {
    stopCalls();
    report?.("系統語音未能播放，請按試聽再試。");
  };
  try {
    voice ??= findVoice();
    if (!voice || !synth || !window.SpeechSynthesisUtterance) {
      // Some browsers populate getVoices asynchronously. Never read an old discard.
      pending = phrase;
      timer = window.setTimeout(() => { pending = undefined; }, 1200);
      return;
    }
    const utterance = new SpeechSynthesisUtterance(phrase);
    speech = utterance;
    utterance.lang = voice.lang;
    utterance.voice = voice;
    utterance.rate = 1.1;
    utterance.onstart = () => {
      window.clearTimeout(timer);
      report?.(utterance.voice?.name ?? "");
    };
    utterance.onerror = failed;
    utterance.onend = () => { window.clearTimeout(timer); speech = undefined; };
    timer = window.setTimeout(failed, 2500);
    if (synth.paused) synth.resume();
    synth.speak(utterance);
  } catch { failed(); }
}

export function announce(kind: string, tile?: number) {
  if (typeof window === "undefined" || !callsEnabled()) return;
  if (kind === "DISCARD" && tile != null && tile >= 0 && tile < 34) {
    speak(tile < 27 ? NUMERALS[tile%9] + spokenSuits[Math.floor(tile / 9)] : honors[tile-27]);
  } else if (Object.hasOwn(calls,kind)) {
    speak(calls[kind]);
  }
}

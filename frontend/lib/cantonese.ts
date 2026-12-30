import offsets from "./cantonese-offsets.json";
import { NUMERALS } from "./tiles";

const spokenSuits = ["萬","索","筒"];
const calls: Record<string,string> = {PON:"碰",CHI:"上",KONG:"槓",HU:"滸",TSUMO:"自摸",FLOWER:"補花",TING:"聽牌"};
const honors = ["東風","南風","西風","北風","紅中","發財","白板"];
const segments: Record<string,number[]> = offsets; // start and duration in the bundled eSpeak NG yue recording
let enabled: boolean | undefined;
export function callsEnabled() {
  if (enabled !== undefined) return enabled;
  try { return localStorage.getItem("quelong.calls") === "on"; } catch { return false; }
}

let ctx: AudioContext | undefined;
let decoded: AudioBuffer | undefined;
let loading: Promise<AudioBuffer> | undefined;
let node: AudioBufferSourceNode | undefined;
let clip: HTMLAudioElement | undefined;
let speech: SpeechSynthesisUtterance | undefined;
let timer: number | undefined;
let sequence = 0;

// Resume synchronously inside a user gesture, before fetching or decoding.
export function unlockCalls() {
  if (!callsEnabled() || !window.AudioContext) return;
  try {
    if (!ctx || ctx.state === "closed") ctx = new AudioContext();
    if (ctx.state !== "running") void ctx.resume().catch(() => {});
    const audio = ctx;
    if (!loading) {
      loading = fetch("/cantonese-v2.mp3").then(async res => {
        if (!res.ok) throw Error("Voice pack unavailable");
        decoded = await audio.decodeAudioData(await res.arrayBuffer());
        return decoded;
      });
      void loading.catch(() => { loading = undefined; });
    }
  } catch { /* speech synthesis can still work */ }
}

function cancelSpeech() {
  if (!speech) return;
  speech.onstart = speech.onerror = speech.onend = null;
  speech = undefined;
  window.speechSynthesis?.cancel();
}

export function stopCalls() {
  sequence++;
  window.clearTimeout(timer);
  node?.stop();
  node = undefined;
  if (clip) {
    clip.onerror = null;
    clip.pause();
    clip = undefined;
  }
  cancelSpeech();
}

export function setCalls(on: boolean) {
  enabled = on;
  try { localStorage.setItem("quelong.calls", on ? "on" : "off"); } catch { /* session only */ }
  if (on) announce("DISCARD",0);
  else stopCalls();
}

let forcePack: boolean | undefined;
export function packSelected() {
  if (forcePack !== undefined) return forcePack;
  try { return localStorage.getItem("quelong.pack") === "on"; } catch { return false; }
}
export function selectPack(value: boolean) {
  forcePack = value;
  try { localStorage.setItem("quelong.pack",value ? "on" : "off"); } catch { /* session only */ }
  announce("DISCARD",8);
}
export function announce(kind: string, tile?: number) {
  if (typeof window === "undefined" || !callsEnabled()) return;
  let phrase = calls[kind];
  let key = kind;
  if (kind === "DISCARD" && tile != null && tile >= 0 && tile < 34) {
    phrase = tile < 27 ? NUMERALS[tile%9] + spokenSuits[Math.floor(tile / 9)] : honors[tile-27];
    key = String(tile);
  }
  if (!phrase || !Object.hasOwn(segments,key)) return;
  stopCalls();
  unlockCalls();
  const id = sequence;
  let retried = false;
  const fallback = async () => {
    if (id !== sequence || retried) return;
    retried = true;
    window.clearTimeout(timer);
    cancelSpeech();
    clip?.pause();
    try {
      const buffer = await loading;
      if (id !== sequence || !buffer || !ctx || ctx.state !== "running") return;
      const [start, length] = segments[key];
      node = ctx.createBufferSource();
      node.buffer = buffer;
      node.connect(ctx.destination);
      node.start(0,start,length);
    } catch { /* allow a fresh download on the next gesture */ }
  };
  const root = process.env.NEXT_PUBLIC_CANTONESE_CLIPS;
  // Device voices may choose the wrong tone for standalone 上 or 滸.
  // Prefer the verified soeng5 / wu2 clips when Web Audio is ready.
  const fixedTone = (kind === "CHI" || kind === "HU") && decoded && ctx?.state === "running";
  if (fixedTone || packSelected()) return void fallback();
  const started = () => { if (sequence === id) window.clearTimeout(timer); };
  timer = window.setTimeout(fallback, 520);
  try {
    if (root) {
      clip = new Audio(root+"/"+key+".mp3");
      clip.onerror = () => void fallback();
      void clip.play().then(started, fallback);
      return;
    }
    const synth = window.speechSynthesis;
    const voice = synth?.getVoices().find(v => /^(yue|zh[-_]HK|zh[-_]Hant[-_]HK)/i.test(v.lang));
    if (!voice) return void fallback();
    speech = new SpeechSynthesisUtterance(phrase);
    speech.lang = voice.lang;
    speech.voice = voice;
    speech.rate = 1.1;
    speech.onstart = started;
    speech.onerror = () => void fallback();
    speech.onend = () => {
      if (sequence === id) { started(); speech = undefined; }
    };
    if (synth.paused) synth.resume();
    synth.speak(speech);
  } catch { void fallback(); }
}

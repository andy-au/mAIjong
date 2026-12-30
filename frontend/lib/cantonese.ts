import { useSound } from "./sfx";
import { NUMERALS, tileNameZh } from "./tiles";

export const callsEnabled = () => {
  try { return localStorage.getItem("quelong.calls") === "on"; } catch { return false; }
};
const calls: Record<string,string> = {PON:"碰",CHI:"上",KONG:"槓",HU:"食糊",TSUMO:"自摸",FLOWER:"補花",TING:"聽牌"};
const honors = ["東風","南風","西風","北風","紅中","發財","白板"];
let clip: HTMLAudioElement | undefined;
let speaking = false;
export function stopCalls() {
  clip?.pause();
  if (speaking) window.speechSynthesis?.cancel();
  speaking = false;
}
export function announce(kind: string, tile?: number) {
  if (typeof window === "undefined" || !callsEnabled() || useSound.getState().muted) return;
  let phrase = calls[kind];
  let key = kind;
  if (kind === "DISCARD" && tile != null && tile >= 0 && tile < 34) {
    phrase = tile < 27 ? NUMERALS[tile%9] + tileNameZh(tile).slice(1) : honors[tile-27];
    key = String(tile);
  }
  if (!phrase) return;
  stopCalls();
  const root = process.env.NEXT_PUBLIC_CANTONESE_CLIPS;
  if (root) {
    clip = new Audio(root + "/" + key + ".mp3");
    void clip.play().catch(()=>undefined);
    return;
  }
  const synth = window.speechSynthesis;
  if (!synth) return;
  const voice = synth.getVoices().find(v => /^(yue|zh[-_]HK|zh[-_]Hant[-_]HK)/i.test(v.lang));
  const utterance = new SpeechSynthesisUtterance(phrase);
  utterance.lang = "zh-HK";
  if (voice) utterance.voice = voice;
  utterance.rate = 1.1;
  speaking = true;
  synth.speak(utterance);
}

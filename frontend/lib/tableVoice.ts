// Self-contained WAV packets also work in the chat history audio controls.
export function wavPacket(samples: Int16Array): string {
  const bytes = new Uint8Array(44 + samples.byteLength);
  const header = new DataView(bytes.buffer);
  const text = (offset: number, s: string) => bytes.set(new TextEncoder().encode(s), offset);
  text(0, "RIFF");
  header.setUint32(4, bytes.length - 8, true);
  text(8, "WAVEfmt ");
  header.setUint32(16, 16, true);
  header.setUint16(20, 1, true);
  header.setUint16(22, 1, true);
  header.setUint32(24, 16000, true);
  header.setUint32(28, 32000, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  text(36, "data");
  header.setUint32(40, samples.byteLength, true);
  bytes.set(new Uint8Array(samples.buffer), 44);
  return btoa(String.fromCharCode(...bytes));
}

export type VoiceMessage = {seat: number; data?: string};
const levels = new Map<number, number>();
export const volume = (seat: number) => levels.get(seat) ?? 1;
export const setVolume = (seat: number, value: number) => {
  levels.set(seat, value);
  if (!value) liveVoice.dispatchEvent(new CustomEvent("packet", {detail:{seat}}));
};
export const resetVolumes = () => levels.clear();
export const liveVoice = new EventTarget();

// Schedule each speaker separately so simultaneous voices never cut each other off.
export function listen(ctx: AudioContext, show: (seat: number | null) => void) {
  const queues = new Map<number, {end: number; nodes: Set<AudioBufferSourceNode>}>();
  const playing = new Set<AudioBufferSourceNode>();
  const update = () => {
    for (const [seat, q] of queues) {
      for (const node of q.nodes) if (playing.has(node)) return show(seat);
    }
    show(null);
  };
  const cancel = (seat: number) => {
    const q = queues.get(seat);
    queues.delete(seat);
    q?.nodes.forEach(node => { playing.delete(node); node.stop(); });
    update();
  };
  const receive = (event: Event) => {
    const {seat, data} = (event as CustomEvent<VoiceMessage>).detail;
    if (!data || !volume(seat)) return cancel(seat);
    if (ctx.state !== "running") return;
    let q = queues.get(seat);
    if (!q) {
      q = {end: 0, nodes: new Set()};
      queues.set(seat, q);
    }
    const queue = q;
    const bytes = Uint8Array.from(atob(data), c => c.charCodeAt(0));
    void ctx.decodeAudioData(bytes.buffer).then(buffer => {
      if (queues.get(seat) !== queue || ctx.state !== "running" || queue.end > ctx.currentTime + .55) return;
      const samples = buffer.getChannelData(0);
      if (!samples.some(x => Math.abs(x) > .003)) return;
      const node = ctx.createBufferSource();
      node.buffer = buffer;
      const gain = ctx.createGain();
      gain.gain.value = volume(seat);
      node.connect(gain).connect(ctx.destination);
      // Leave a small buffer for network jitter at the start of a phrase.
      const start = queue.end < ctx.currentTime ? ctx.currentTime + .06 : queue.end;
      node.start(start);
      queue.end = start + buffer.duration;
      queue.nodes.add(node);
      const timer = window.setTimeout(() => {
        if (queue.nodes.has(node) && queues.get(seat) === queue && ctx.state === "running") {
          playing.add(node);
          update();
        }
      }, (start - ctx.currentTime) * 1000);
      node.onended = () => {
        clearTimeout(timer);
        queue.nodes.delete(node);
        playing.delete(node);
        node.disconnect();
        gain.disconnect();
        update();
      };
    }).catch(() => { /* skip unsupported legacy fragments */ });
  };
  liveVoice.addEventListener("packet", receive);
  return () => {
    liveVoice.removeEventListener("packet", receive);
    for (const seat of queues.keys()) cancel(seat);
  };
}

import { useGame } from "@/store/gameStore";
import { liveVoice, volume } from "./tableVoice";

type Signal = { seat: number; kind: "hello" | "ready" | "offer" | "answer"; sdp?: string };
type Peer = { pc: RTCPeerConnection; sender?: RTCRtpSender; gain?: GainNode; meter?: AnalyserNode; silent: boolean };

// One bidirectional audio transceiver per pair. The lower seat always offers.
// Gather candidates before signalling to keep the game socket clear of ICE bursts.
export function voiceMesh(ctx: AudioContext, me: number, media: MediaStream | null) {
  const peers = new Map<number, Peer>();
  const direct = new Set<number>();
  let track = media?.getAudioTracks()[0] ?? null;
  let closed = false;
  const send = (to: number, kind: Signal["kind"], sdp?: string) =>
    useGame.getState().sender?.({ type: "RTC", payload: { to, kind, sdp } });
  const drop = (id: number) => {
    const p = peers.get(id);
    peers.delete(id);
    direct.delete(id);
    p?.gain?.disconnect();
    p?.pc.close();
  };
  async function negotiate(id: number, offer?: string) {
    drop(id);
    const pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
    const peer: Peer = { pc, silent: false };
    peers.set(id, peer);
    pc.ontrack = e => {
      if (e.track.kind !== "audio" || peers.get(id) !== peer) return;
      const source = ctx.createMediaStreamSource(new MediaStream([e.track]));
      const meter = peer.meter = ctx.createAnalyser();
      meter.fftSize = 512;
      const gain = peer.gain = ctx.createGain();
      gain.gain.value = volume(id);
      source.connect(meter).connect(gain).connect(ctx.destination);
    };
    pc.onconnectionstatechange = () => {
      if (peers.get(id) !== peer) return;
      if (pc.connectionState === "connected") {
        direct.add(id);
        liveVoice.dispatchEvent(new CustomEvent("packet", {detail: {seat:id}}));
      } else direct.delete(id);
    };
    try {
      if (offer) {
        await pc.setRemoteDescription({type:"offer", sdp:offer});
        const audio = pc.getTransceivers().find(t => t.receiver.track.kind === "audio");
        if (!audio) throw new Error("Missing audio");
        audio.direction = "sendrecv";
        peer.sender = audio.sender;
        await audio.sender.replaceTrack(track);
      } else peer.sender = pc.addTransceiver(track ?? "audio", {direction:"sendrecv"}).sender;
      await pc.setLocalDescription(offer ? await pc.createAnswer() : await pc.createOffer());
      if (pc.iceGatheringState !== "complete") await new Promise<void>(resolve => {
        const timer = window.setTimeout(resolve, 3000);
        pc.onicegatheringstatechange = () => {
          if (pc.iceGatheringState === "complete") { clearTimeout(timer); resolve(); }
        };
      });
      if (!closed && peers.get(id) === peer) send(id, offer ? "answer" : "offer", pc.localDescription?.sdp);
    } catch { if (peers.get(id) === peer) drop(id); }
  }
  const receive = (event: Event) => {
    const {seat:id,kind,sdp} = (event as CustomEvent<Signal>).detail;
    if (id === me) return;
    const peer = peers.get(id);
    if (kind === "hello" && id < me) send(id,"ready");
    if (id > me && (kind === "hello" || (kind === "ready" && !peer))) void negotiate(id).catch(() => drop(id));
    if (id < me && kind === "offer" && sdp) void negotiate(id,sdp).catch(() => drop(id));
    if (kind === "answer" && sdp && id > me && peer?.pc.signalingState === "have-local-offer")
      void peer.pc.setRemoteDescription({type:"answer",sdp}).catch(() => undefined);
  };
  const samples = new Float32Array(512);
  const timer = window.setInterval(() => {
    let speaker: number | null = null;
    for (const [id, p] of peers) {
      if (!p.gain || !p.meter) continue;
      const gain = direct.has(id) && !p.silent ? volume(id) : 0;
      p.gain.gain.value = gain;
      if (!gain || ctx.state !== "running") continue;
      p.meter.getFloatTimeDomainData(samples);
      if (samples.some(x=>Math.abs(x) > .015)) speaker = id;
    }
    if (speaker !== useGame.getState().rtcSeat) useGame.setState({rtcSeat:speaker});
  }, 100);
  const mute = (event: Event) => {
    const {seat, muted} = (event as CustomEvent).detail;
    const peer = peers.get(seat);
    if (peer) peer.silent = muted;
  };
  liveVoice.addEventListener("signal",receive);
  liveVoice.addEventListener("mute",mute);
  for (let id=0; id<4; id++) if (id !== me) send(id,"hello");
  return {
    direct,
    replace(next: MediaStream | null) {
      track = next?.getAudioTracks()[0] ?? null;
      for (const [id,p] of peers) void p.sender?.replaceTrack(track).catch(()=>drop(id));
    },
    close() {
      closed = true;
      clearInterval(timer);
      liveVoice.removeEventListener("signal",receive);
      liveVoice.removeEventListener("mute",mute);
      for (const id of peers.keys()) drop(id);
      useGame.setState({rtcSeat:null});
    },
  };
}

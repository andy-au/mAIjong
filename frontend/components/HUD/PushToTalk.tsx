"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";
import { useGame } from "@/store/gameStore";

import { voiceMesh } from "@/lib/rtcVoice";
import { listen, resetVolumes, wavPacket } from "@/lib/tableVoice";

export function PushToTalk({ compact = false }: { compact?: boolean }) {
  const [active, setActive] = useState(false);
  const [error, setError] = useState("");
  const [blocked, setBlocked] = useState(false);
  const context = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const capture = useRef<AudioWorkletNode | null>(null);
  const generation = useRef(0);
  const mesh = useRef<ReturnType<typeof voiceMesh> | null>(null);
  const seat = useGame(s => s.seat);
  const sender = useGame(s => s.sender);

  const stop = useCallback(() => {
    generation.current++;
    mesh.current?.replace(null);
    if (capture.current) {
      capture.current.port.onmessage = null;
      capture.current.port.close();
      capture.current.disconnect();
      capture.current = null;
    }
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
  }, []);

  const start = useCallback(async () => {
    const ctx = context.current;
    if (!ctx) return;
    const id = ++generation.current;
    setError("");
    setActive(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
      if (id !== generation.current) {
        media.getTracks().forEach(track => track.stop());
        return;
      }
      stream.current = media;
      mesh.current?.replace(media);
      useGame.getState().sender?.({type:"VOICE_UNMUTE",payload:{}});
      media.getAudioTracks()[0].onended = () => {
        if (id !== generation.current) return;
        stop();
        setActive(false);
        useGame.getState().sender?.({ type: "VOICE_MUTE", payload: {} });
      };
      void ctx.resume().catch(() => setBlocked(true));
      if (!ctx.audioWorklet && mesh.current) return;
      await ctx.audioWorklet.addModule("/table-voice.js");
      if (id !== generation.current) return;
      const node = new AudioWorkletNode(ctx, "table-voice", { numberOfOutputs: 0 });
      capture.current = node;
      node.port.onmessage = ({ data }) => {
        if (id === generation.current && media.active && ctx.state === "running") {
          const game = useGame.getState();
          const direct = [...(mesh.current?.direct ?? [])];
          if (game.room?.seats.some(s => s && !s.is_bot && s.seat !== game.seat && !direct.includes(s.seat))) {
            game.sender?.({type:"VOICE",payload:{data:wavPacket(data),mime:"audio/wav",duration_ms:200,direct}});
          }
        }
      };
      ctx.createMediaStreamSource(media).connect(node);
    } catch {
      if (id !== generation.current) return;
      stop();
      setActive(false);
      setError("無法使用咪高峰，請檢查瀏覽器權限");
    }
  }, [stop]);

  const unlock = useCallback(() => {
    const ctx = context.current;
    if (ctx && ctx.state !== "running") void ctx.resume().catch(() => setBlocked(true));
  }, []);

  useEffect(() => {
    if (!window.AudioContext) { setError("此瀏覽器不支援語音"); return; }
    let ctx: AudioContext | undefined;
    let detach: () => void;
    try {
      ctx = new AudioContext();
      detach = listen(ctx, liveSeat => useGame.setState({ liveSeat }));
    } catch {
      if (ctx) void ctx.close().catch(() => undefined);
      setError("此瀏覽器暫時無法啟動語音");
      return;
    }
    context.current = ctx;
    ctx.onstatechange = () => {
      setBlocked(ctx.state !== "running");
      if (ctx.state !== "running") useGame.setState({ liveSeat: null });
    };
    setBlocked(ctx.state !== "running");
    document.addEventListener("click", unlock);
    document.addEventListener("touchend", unlock);
    void start();
    return () => {
      document.removeEventListener("click", unlock);
      document.removeEventListener("touchend", unlock);
      stop();
      detach();
      resetVolumes();
      context.current = null;
      ctx.onstatechange = null;
      void ctx.close();
    };
  }, [start, stop, unlock]);

  useEffect(() => {
    if (!context.current || seat === null || !sender || typeof RTCPeerConnection === "undefined") return;
    let peers: ReturnType<typeof voiceMesh>;
    try { peers = voiceMesh(context.current, seat, stream.current); }
    catch { return; }
    mesh.current = peers;
    return () => { peers.close(); mesh.current = null; };
  }, [seat, sender]);

  const toggleMute = () => {
    if (!active) { unlock(); void start(); return; }
    stop();
    setActive(false);
    useGame.getState().sender?.({ type: "VOICE_MUTE", payload: {} });
  };

  return <div className="relative shrink-0">
    {blocked && <button type="button" onClick={unlock}
      className="absolute right-full mr-1 whitespace-nowrap rounded-lg bg-felt-deep p-2 text-xs text-gold">點按開啟語音</button>}
    <button type="button" onClick={toggleMute}
      className={`touch-none rounded-lg border text-sm ${compact ? "table-top-button h-11 w-11 justify-center" : "px-2 py-1.5"} ${
        error ? "border-red-400 text-red-300" : !active ? "border-white/30 text-mist" : "border-red-400 bg-red-600 text-white"}`}
      aria-label={active ? "關閉咪高峰" : "開啟咪高峰"}
      title={error || (active ? "關閉咪高峰" : "開啟咪高峰")}>
      {compact ? (!active ? <MicOff size={22} aria-hidden="true" /> : <Mic size={22} className="animate-pulse" aria-hidden="true" />)
        : (!active ? "🎙 已靜音" : "🎙 通話中")}
    </button>
    {error && !compact && <p role="alert" className="absolute right-0 top-12 z-40 w-52 rounded bg-felt-deep p-2 text-xs text-red-300">{error}</p>}
  </div>;
}

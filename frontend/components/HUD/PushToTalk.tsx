"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";
import { useGame } from "@/store/gameStore";

const CHUNK_MS = 1000;
const MAX_BYTES = 100000;

/** Open-table voice chat: one-tap mute/unmute, with bounded relayed clips. */
export function PushToTalk({ compact = false }: { compact?: boolean }) {
  const sendVoice = useGame((s) => s.sendVoice);
  const [active, setActive] = useState(false);
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const activeRef = useRef(false);
  const mime = useRef("audio/webm");

  const sendChunk = useCallback((blob: Blob) => {
    if (!blob.size || blob.size > MAX_BYTES) return;
    void new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
      reader.onerror = () => reject(new Error("read failed"));
      reader.readAsDataURL(blob);
    }).then((data) => {
      if (data) sendVoice(data, mime.current, CHUNK_MS);
    }).catch(() => undefined);
  }, [sendVoice]);

  const stop = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
    recorder.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    activeRef.current = false;
    setActive(false);
  }, []);

  const start = useCallback(async () => {
    if (activeRef.current) return;
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("此瀏覽器不支援語音通話");
      return;
    }
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      const supported = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      mime.current = supported?.split(";")[0] ?? "audio/webm";
      const rec = new MediaRecorder(media, {
        ...(supported ? { mimeType: supported } : {}),
        audioBitsPerSecond: 48000,
      });
      rec.ondataavailable = (event) => sendChunk(event.data);
      rec.onstop = () => {
        media.getTracks().forEach((track) => track.stop());
        if (stream.current === media) stream.current = null;
      };
      stream.current = media;
      recorder.current = rec;
      rec.start(CHUNK_MS);
      activeRef.current = true;
      setActive(true);
      setMuted(false);
    } catch {
      setError("無法使用咪高峰，請檢查瀏覽器權限");
    }
  }, [sendChunk]);

  useEffect(() => {
    // Request permission on table entry. Privacy modes that require a gesture
    // leave a one-tap retry button instead of blocking the table.
    void start();
    return () => stop();
  }, [start, stop]);

  const toggleMute = () => {
    if (!active) { void start(); return; }
    const next = !muted;
    stream.current?.getAudioTracks().forEach((track) => { track.enabled = !next; });
    setMuted(next);
  };

  return <div className="relative shrink-0">
    <button type="button" onClick={toggleMute}
      className={`touch-none rounded-lg border text-sm ${compact ? "table-top-button h-11 w-11 justify-center" : "px-2 py-1.5"} ${
        error ? "border-red-400 text-red-300" : muted || !active ? "border-white/30 text-mist" : "border-red-400 bg-red-600 text-white"}`}
      aria-label={active ? (muted ? "開啟咪高峰" : "關閉咪高峰") : "開啟咪高峰"}
      title={error || (active ? (muted ? "開啟咪高峰" : "關閉咪高峰") : "開啟咪高峰")}>
      {compact ? (muted || !active ? <MicOff size={22} aria-hidden="true" /> : <Mic size={22} className="animate-pulse" aria-hidden="true" />)
        : (muted || !active ? "🎙 已靜音" : "🎙 通話中")}
    </button>
    {error && !compact && <p role="alert" className="absolute right-0 top-12 z-40 w-52 rounded bg-felt-deep p-2 text-xs text-red-300">{error}</p>}
  </div>;
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useGame } from "@/store/gameStore";
import { Mic } from "lucide-react";

const MAX_MS = 10000;
const MAX_BYTES = 100000;

export function PushToTalk({ compact = false }: { compact?: boolean }) {
  const sendVoice = useGame((s) => s.sendVoice);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const started = useRef(0);
  const pressed = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const stop = useCallback(() => {
    pressed.current = false;
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    if (recorder.current?.state === "recording") recorder.current.stop();
    setRecording(false);
  }, []);
  useEffect(() => {
    window.addEventListener("pointerup", stop);
    window.addEventListener("blur", stop);
    return () => {
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("blur", stop);
      if (timer.current) clearTimeout(timer.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, [stop]);

  const start = async () => {
    if (pressed.current) return;
    pressed.current = true;
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("此瀏覽器不支援語音錄製"); pressed.current = false; return;
    }
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!pressed.current) { media.getTracks().forEach((track) => track.stop()); return; }
      const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const rec = new MediaRecorder(media, { ...(mime ? { mimeType: mime } : {}), audioBitsPerSecond: 48000 });
      const chunks: BlobPart[] = [];
      rec.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      rec.onstop = async () => {
        media.getTracks().forEach((track) => track.stop());
        stream.current = null;
        recorder.current = null;
        const duration = Math.min(MAX_MS, Date.now() - started.current);
        const blob = new Blob(chunks, { type: rec.mimeType });
        if (duration < 250 || !blob.size) return;
        if (blob.size > MAX_BYTES) { setError("語音太長，請縮短至 10 秒內"); return; }
        const base64 = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
          reader.onerror = () => reject(new Error("read failed"));
          reader.readAsDataURL(blob);
        });
        sendVoice(base64, rec.mimeType.split(";")[0], duration);
      };
      stream.current = media;
      recorder.current = rec;
      started.current = Date.now();
      rec.start();
      setRecording(true);
      timer.current = setTimeout(stop, MAX_MS);
    } catch {
      pressed.current = false;
      setError("無法使用咪高峰，請檢查瀏覽器權限");
    }
  };

  return <div className="relative shrink-0">
    <button type="button" onPointerDown={(event) => { event.preventDefault(); void start(); }} onPointerLeave={stop} onPointerCancel={stop}
      className={`touch-none rounded-lg border text-sm ${compact ? "table-top-button h-11 w-11 justify-center" : "px-2 py-1.5"} ${recording ? "border-red-400 bg-red-600 text-white" : "border-gold/50 text-gold"}`}
      aria-label="按住說話，放手送出" title="按住說話，放手送出">
      {compact ? <Mic size={22} className={recording ? "animate-pulse" : ""} aria-hidden="true" /> : recording ? "● 放手送出" : "🎙 按住說話"}
    </button>
    {error && <p role="alert" className="absolute right-0 top-12 z-40 w-44 rounded bg-felt-deep p-2 text-xs text-red-300">{error}</p>}
  </div>;
}

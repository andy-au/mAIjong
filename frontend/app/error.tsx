"use client";

import { useState } from "react";

export default function ApplicationError({error, reset}: {
  error: Error & {digest?: string}; reset: () => void;
}) {
  const [details, setDetails] = useState("");
  const [copied, setCopied] = useState(false);
  function diagnostic() {
    const text = [
      error.name, error.message, error.digest ? `編號 ${error.digest}` : "",
      location.origin + location.pathname, navigator.userAgent,
    ].filter(Boolean).join("\n");
    setDetails(text);
    void navigator.clipboard?.writeText(text).then(()=>setCopied(true)).catch(()=>undefined);
  }
  return <main className="flex min-h-dvh items-center justify-center bg-[#092b24] p-6 text-[#fff5dc]">
    <div className="w-full max-w-lg rounded-2xl border border-[#bd9c5c] bg-black/20 p-6">
      <h1 className="text-xl font-bold">遊戲載入遇到問題</h1>
      <p className="my-4 text-sm leading-relaxed">請重試。如果再次出現，請複製錯誤資料，方便我們修正。</p>
      <div className="flex gap-3">
        <button className="rounded-lg bg-[#eac77e] px-4 py-3 font-bold text-[#152e26]" onClick={reset}>重試</button>
        <button className="rounded-lg border border-white/30 px-4 py-3" onClick={diagnostic}>{copied ? "已複製" : "複製錯誤資料"}</button>
      </div>
      {details && <textarea aria-label="錯誤資料" readOnly value={details}
        className="mt-4 h-40 w-full rounded bg-black/30 p-3 text-xs"/>}
    </div>
  </main>;
}

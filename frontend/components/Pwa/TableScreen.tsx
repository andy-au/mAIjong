"use client";

import { useEffect, useState } from "react";

export function useTableScreen(enabled: boolean) {
  const [full, setFull] = useState(false);
  const [awake, setAwake] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let lock: WakeLockSentinel | undefined;
    let disposed = false;
    let requesting = false;
    const sync = async () => {
      setFull(Boolean(document.fullscreenElement));
      if (document.hidden || !navigator.wakeLock || requesting || (lock && !lock.released)) return;
      requesting = true;
      try {
        const next = await navigator.wakeLock.request("screen");
        if (disposed || document.hidden) { await next.release(); return; }
        lock = next;
        setAwake(true);
        next.addEventListener("release", () => { if (!disposed && lock === next) setAwake(false); });
      } catch { setAwake(false); }
      finally { requesting = false; }
    };
    void sync();
    document.addEventListener("visibilitychange", sync);
    document.addEventListener("fullscreenchange", sync);
    return () => {
      disposed = true;
      void lock?.release();
      document.removeEventListener("visibilitychange", sync);
      document.removeEventListener("fullscreenchange", sync);
    };
  }, [enabled]);
  if (!enabled || typeof document === "undefined") return null;
  return <>
    {document.fullscreenEnabled ? <button className="table-top-button" onClick={async () => {
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await document.documentElement.requestFullscreen();
        setError(false);
      } catch { setError(true); }
    }}>{full ? "退出全螢幕" : "全螢幕"}</button> :
      !matchMedia("(display-mode: standalone)").matches && <p className="px-1 text-xs text-mist">用瀏覽器分享選單加入主畫面，再從圖示開啟。</p>}
    {error && <span role="alert">無法切換全螢幕</span>}
    <span className="px-1 text-xs text-mist">{awake ? "螢幕保持亮著" : "依系統設定鎖屏"}</span>
  </>;
}

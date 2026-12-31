"use client";

import { useEffect, useState } from "react";
import { TILE_H, TILE_W, type TileBack, ensureTileFont, tileDataUrl } from "@/lib/tilePainter";
import { tileName } from "@/lib/tiles";

type Props = { id: number | null; width?: number; className?: string; title?: string; back?: TileBack };

/** DOM tile picture rendered from the shared canvas painter. */
export function TileImage({ id, width = 36, className, title, back }: Props) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    ensureTileFont().then((font) => {
      if (alive) setSrc(tileDataUrl(id, font, back));
    }).catch(() => { /* Canvas or font access can be denied by browser privacy settings. */ });
    return () => {
      alive = false;
    };
  }, [id, back]);
  const height = (width * TILE_H) / TILE_W;
  const label = id === null ? "蓋牌" : tileName(id);
  return src ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} width={width} height={height} alt={label} title={title ?? label}
      className={className} draggable={false} />
  ) : (
    <span style={{ width, height }} className={`inline-flex items-center justify-center rounded-md border border-[#ddd5bf] bg-[#fffaf0] text-center text-sm font-bold text-[#153c32] ${className ?? ""}`}
      aria-label={label}>{label}</span>
  );
}

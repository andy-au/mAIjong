type QueLongLogoProps = {
  size?: "nav" | "hero";
  poweredBy?: string;
};

/** A mahjong tile with a coiled dragon and its pearl. */
function DragonTile({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 104 116" fill="none" aria-hidden="true">
      <path d="M13 5h76a10 10 0 0 1 10 10v85a11 11 0 0 1-11 11H16a11 11 0 0 1-11-11V16A11 11 0 0 1 13 5Z" fill="#126F57" stroke="#FFCC3D" strokeWidth="4" />
      <path d="M14 4h71a10 10 0 0 1 10 10v80a10 10 0 0 1-10 10H14A10 10 0 0 1 4 94V14A10 10 0 0 1 14 4Z" fill="#FFF8DE" stroke="#FFCC3D" strokeWidth="4" />
      <path d="M76 22c-5-4-13-3-19 1l-7 7 8 1 7-4 10 2-4 5-10 1c-5 1-8 5-8 10 0 5 4 8 8 10l8 3c5 2 8 6 7 11-1 8-10 14-22 16-15 2-31-4-34-17-2-9 3-19 12-22 6-2 12 0 14 5 2 6-1 12-6 15" stroke="#0D684F" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="m56 22-3-8m13 8 3-8M31 78l-8 8m22 1-3 9m25-12 5 8" stroke="#0D684F" strokeWidth="5" strokeLinecap="round" />
      <path d="m71 36 12-4m-12 8 12 2" stroke="#0D684F" strokeWidth="3" strokeLinecap="round" />
      <circle cx="72" cy="27" r="2.5" fill="#FF4D6A" />
      <circle cx="29" cy="24" r="7" fill="#FFCC3D" stroke="#D78B1E" strokeWidth="2" />
      <circle cx="27" cy="22" r="2" fill="#FFF8DE" />
    </svg>
  );
}

export function QueLongLogo({ size = "hero", poweredBy = "麥醬" }: QueLongLogoProps) {
  if (size === "nav") {
    return (
      <span className="inline-flex items-center gap-2.5">
        <DragonTile className="h-11 w-10 shrink-0 drop-shadow-[0_3px_0_rgb(0_0_0/0.25)]" />
        <span className="flex flex-col leading-none">
          <span className="font-display text-2xl font-black tracking-[0.08em] text-gold">雀龍</span>
          <span className="mt-1 text-[10px] font-semibold tracking-[0.04em] text-mist">Powered by {poweredBy}</span>
        </span>
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-3 sm:gap-5">
      <DragonTile className="h-[82px] w-[74px] shrink-0 drop-shadow-[0_8px_0_rgb(0_0_0/0.25)] sm:h-[116px] sm:w-[104px]" />
      <span className="font-display text-[clamp(4rem,12vw,7rem)] leading-none font-black tracking-[0.04em] whitespace-nowrap drop-shadow-[0_7px_0_rgb(0_0_0/0.25)]">
        <span className="text-ivory">雀</span><span className="text-gold">龍</span>
      </span>
    </span>
  );
}

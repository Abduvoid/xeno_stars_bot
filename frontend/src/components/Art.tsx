"use client";
/** Hand-made SVG art: crisp on every screen, ~1 KB each, no image requests. */
import { useId } from "react";

const STAR = "M24 3.5l5.9 12.1 13.3 1.9-9.6 9.4 2.3 13.2L24 33.9l-11.9 6.2 2.3-13.2-9.6-9.4 13.3-1.9z";

export function StarArt({ size = 40, className = "" }: { size?: number; className?: string }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}a`} x1="10" y1="4" x2="38" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFF4C7" /><stop offset=".45" stopColor="#F8C946" /><stop offset="1" stopColor="#D98A0B" />
        </linearGradient>
        <linearGradient id={`${id}b`} x1="24" y1="4" x2="24" y2="24" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff" stopOpacity=".75" /><stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={STAR} fill={`url(#${id}a)`} stroke="#B86E05" strokeWidth="1.2" strokeLinejoin="round" />
      <path d="M24 7.5l4.6 9.4 7.6 1.1L24 25.5 11.8 18l7.6-1.1z" fill={`url(#${id}b)`} />
    </svg>
  );
}

export function PremiumArt({ size = 40, className = "" }: { size?: number; className?: string }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}a`} x1="8" y1="6" x2="40" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#E9D5FF" /><stop offset=".5" stopColor="#A78BFA" /><stop offset="1" stopColor="#6D28D9" />
        </linearGradient>
      </defs>
      <path d={STAR} fill={`url(#${id}a)`} stroke="#5B21B6" strokeWidth="1.2" strokeLinejoin="round" />
      <path d="M24 9l4 8.2 6.6 1L24 24.6 13.4 18.2l6.6-1z" fill="#fff" opacity=".28" />
      <path d="M41 4l.9 2.6L44.5 7.5l-2.6.9L41 11l-.9-2.6-2.6-.9 2.6-.9zM6 30l.7 2 2 .7-2 .7L6 35.4l-.7-2-2-.7 2-.7z" fill="#C4B5FD" />
    </svg>
  );
}

export function GiftArt({ size = 40, className = "" }: { size?: number; className?: string }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}a`} x1="8" y1="18" x2="40" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#7DD3FC" /><stop offset="1" stopColor="#2563EB" />
        </linearGradient>
        <linearGradient id={`${id}b`} x1="20" y1="10" x2="28" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FDE68A" /><stop offset="1" stopColor="#E5A91F" />
        </linearGradient>
      </defs>
      <rect x="8" y="20" width="32" height="22" rx="4" fill={`url(#${id}a)`} />
      <rect x="5.5" y="14" width="37" height="8" rx="3" fill="#60A5FA" />
      <rect x="21" y="14" width="6" height="28" fill={`url(#${id}b)`} />
      <path d="M24 14c-3-6-10-8-11-3.5C12.3 14 19 14 24 14zm0 0c3-6 10-8 11-3.5C35.7 14 29 14 24 14z" fill={`url(#${id}b)`} stroke="#B7820F" strokeWidth=".8" />
    </svg>
  );
}

export function TrophyArt({ size = 40, className = "" }: { size?: number; className?: string }) {
  const id = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}a`} x1="12" y1="6" x2="36" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFF4C7" /><stop offset=".5" stopColor="#F5C451" /><stop offset="1" stopColor="#C88A0C" />
        </linearGradient>
      </defs>
      <path d="M14 8h20v8c0 6-4.5 11-10 11S14 22 14 16z" fill={`url(#${id}a)`} />
      <path d="M14 11H8c0 6 3 9 7 9.5M34 11h6c0 6-3 9-7 9.5" fill="none" stroke="#E5A91F" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M21 27h6l1 7h-8z" fill="#E5A91F" /><rect x="15" y="34" width="18" height="6" rx="2" fill={`url(#${id}a)`} />
    </svg>
  );
}

/** Brand mark + wordmark. */
export function Logo({ size = 30, word = true }: { size?: number; word?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <StarArt size={size} className="-rotate-12 drop-shadow-[0_4px_10px_rgba(245,196,81,.35)]" />
      {word && <span className="font-display text-[17px] font-extrabold leading-none tracking-tight">XENO<span className="gold-text">STARS</span></span>}
    </div>
  );
}

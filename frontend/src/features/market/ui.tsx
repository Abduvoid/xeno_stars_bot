"use client";
/* Winter look for the NFT pages: falling snow, frosted cards, the NFT's own backdrop colours. */
import { useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { errText, ApiError } from "@/services/api";
import { openLink } from "@/services/telegram";
import { MARKET_ERR, type NftLook } from "./types";

export const marketErr = (e: unknown) => (e instanceof ApiError && MARKET_ERR[e.code]) || errText(e);
const hex = (n: number) => `#${n.toString(16).padStart(6, "0")}`;

export function Winter({ children }: { children: ReactNode }) {
  return (
    <div className="winter relative -mx-2 overflow-hidden rounded-[26px] p-3">
      <div aria-hidden className="snow snow-far" /><div aria-hidden className="snow snow-near" />
      <div className="relative space-y-3">{children}</div>
    </div>
  );
}

export function NftCard({ nft, badge, children }: { nft: NftLook; badge?: string; children?: ReactNode }) {
  const [broken, setBroken] = useState(false);
  return (
    <div className="frost flex min-w-0 flex-col overflow-hidden rounded-[20px]">
      <button onClick={() => openLink(`https://t.me/nft/${nft.name}`)} aria-label={`${nft.title} #${nft.number}`}
        className="press relative flex aspect-square w-full items-center justify-center"
        style={{ background: `radial-gradient(circle at 50% 40%, ${hex(nft.center_color)} 0%, ${hex(nft.edge_color)} 100%)` }}>
        {broken ? <span className="font-display text-2xl font-bold text-white/80">#{nft.number}</span> :
          // eslint-disable-next-line @next/next/no-img-element
          <img src={`/api/public/nft/${nft.name}/image/`} alt="" loading="lazy" onError={() => setBroken(true)} className="h-[72%] w-[72%] object-contain drop-shadow-lg" />}
        {badge && <span className="absolute left-2 top-2 rounded-full bg-black/45 px-2 py-0.5 text-[10.5px] font-semibold backdrop-blur">{badge}</span>}
      </button>
      <div className="flex flex-1 flex-col gap-1.5 p-2.5">
        <div className="min-w-0"><p className="truncate text-[13.5px] font-semibold">{nft.title}</p>
          <p className="truncate text-[11.5px] text-sky-100/55">#{nft.number}{nft.model ? ` · ${nft.model}` : ""}</p></div>
        {children}
      </div>
    </div>
  );
}

export const NftGrid = ({ children }: { children: ReactNode }) => <div className="grid grid-cols-2 gap-2.5 min-[480px]:grid-cols-3">{children}</div>;

export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  // Rendered into <body>: inside the animated page a "fixed" overlay is placed relative to the page, not the screen.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/65 backdrop-blur-sm sm:items-center" onClick={onClose}>
      <div className="winter border border-sky-200/20 max-h-[85vh] w-full max-w-md space-y-3 overflow-y-auto rounded-t-[26px] p-5 sm:rounded-[26px]"
        style={{ paddingBottom: "max(1.25rem, env(safe-area-inset-bottom))" }} onClick={(e) => e.stopPropagation()}>
        <p className="font-display text-lg font-bold">{title}</p>
        {children}
      </div>
    </div>,
    document.body,
  );
}

"use client";
/**
 * Premium (custom) emoji in the Mini App. The admin picks them in the bot with /theme; the backend fetches the
 * sticker file through the Bot API and serves it from /api/public/emoji/<id>/ as Lottie JSON, WEBM or WEBP.
 * <Ico slot="star" fallback={<Star/>}/> shows the premium emoji when one is set, otherwise the fallback icon.
 */
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { isLite } from "@/services/device";

type ThemeMap = Record<string, string>;
const ThemeCtx = createContext<ThemeMap>({});

export function EmojiThemeProvider({ children }: { children: ReactNode }) {
  const [map, setMap] = useState<ThemeMap>({});
  useEffect(() => {
    fetch("/api/public/theme/").then((r) => (r.ok ? r.json() : null)).then((t) => t?.emoji && setMap(t.emoji)).catch(() => {});
  }, []);
  return <ThemeCtx.Provider value={map}>{children}</ThemeCtx.Provider>;
}

type Loaded = { kind: "lottie"; data: unknown } | { kind: "video" | "image"; url: string };
const cache = new Map<string, Promise<Loaded | null>>();

function load(id: string): Promise<Loaded | null> {
  if (!cache.has(id)) {
    cache.set(id, fetch(`/api/public/emoji/${id}/`).then(async (r) => {
      if (!r.ok) return null;
      const type = r.headers.get("content-type") || "";
      if (type.includes("json")) return { kind: "lottie", data: await r.json() } as Loaded;
      const url = URL.createObjectURL(await r.blob());
      return { kind: type.includes("webm") ? "video" : "image", url } as Loaded;
    }).catch(() => null));
  }
  return cache.get(id)!;
}

export function TgEmoji({ id, size = 22, fallback = null }: { id: string; size?: number; fallback?: ReactNode }) {
  const [item, setItem] = useState<Loaded | null | undefined>(undefined);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { let live = true; load(id).then((x) => live && setItem(x)); return () => { live = false; }; }, [id]);
  useEffect(() => {
    if (item?.kind !== "lottie" || !box.current) return;
    let anim: { destroy: () => void } | null = null;
    let live = true;
    import("lottie-web/build/player/lottie_light").then(({ default: lottie }) => {
      if (!live || !box.current) return;
      anim = lottie.loadAnimation({ container: box.current, renderer: "svg", loop: !isLite(), autoplay: !isLite(), /* weak phones: a still picture */ animationData: item.data });
    });
    return () => { live = false; anim?.destroy(); };
  }, [item]);
  const style = { width: size, height: size };
  if (item === null) return <>{fallback}</>;            // could not load: plain icon
  if (item === undefined) return <span style={style} className="inline-block" />;
  if (item.kind === "lottie") return <div ref={box} style={style} className="inline-block" />;
  if (item.kind === "video") return <video src={item.url} style={style} autoPlay={!isLite()} loop muted playsInline preload="auto" className="inline-block" />;
  return <img src={item.url} style={style} alt="" className="inline-block" />;
}

/** Theme slot (same names as the bot's /theme) with a fallback icon. */
export function Ico({ slot, fallback, size = 22 }: { slot: string; fallback: ReactNode; size?: number }) {
  const id = useContext(ThemeCtx)[slot];
  return id ? <TgEmoji id={id} size={size} fallback={fallback} /> : <>{fallback}</>;
}

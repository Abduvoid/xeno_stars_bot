"use client";
import { Gift, Home, ReceiptText, Star, Trophy } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Ico } from "@/components/TgEmoji";
import { Avatar } from "@/components/ui";
import { useAuth } from "@/hooks/useAuth";
import { tap, tgPhoto } from "@/services/telegram";

const ITEMS = [
  { href: "/", label: "Asosiy", Icon: Home, slot: "home" },
  { href: "/stars", label: "Stars", Icon: Star, slot: "star" },
  { href: "/gifts", label: "Gift", Icon: Gift, slot: "gift" },
  { href: "/top", label: "Reyting", Icon: Trophy, slot: "top" },
  { href: "/orders", label: "Buyurtma", Icon: ReceiptText, slot: "orders" },
];

/** Floating pill nav. Solid background on purpose: backdrop blur stutters on low-end Android WebViews. */
export function BottomNav() {
  const path = usePathname();
  const { profile } = useAuth();
  const profileActive = path.startsWith("/profile") || path.startsWith("/wallet");
  return (
    <nav className="fixed inset-x-0 bottom-0 z-40 px-3" style={{ paddingBottom: "max(10px, env(safe-area-inset-bottom))" }}>
      <div className="mx-auto flex max-w-xl items-center gap-2">
        <ul className="flex flex-1 items-center justify-between rounded-full border border-white/[.08] bg-ink-700/[.97] p-1.5 shadow-[0_12px_40px_-8px_rgba(0,0,0,.9)]">
          {ITEMS.map(({ href, label, Icon, slot }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <li key={href} className="flex-1">
                <Link href={href} onClick={tap} prefetch
                  className={`flex flex-col items-center gap-0.5 rounded-full py-1.5 text-[10px] font-medium transition-colors duration-200 ${active ? "bg-white/[.09] text-white" : "text-white/45"}`}>
                  <Ico slot={slot} size={22} fallback={<Icon className={`h-[21px] w-[21px] ${active ? "text-gold-400" : ""}`} strokeWidth={active ? 2.4 : 1.8} />} />
                  {label}
                </Link>
              </li>
            );
          })}
        </ul>
        <Link href="/profile" onClick={tap} aria-label="Profil"
          className={`press shrink-0 rounded-full border bg-ink-700 p-1.5 ${profileActive ? "border-gold-400/70" : "border-white/[.08]"}`}>
          <Avatar src={profile?.photo_url || tgPhoto()} name={profile?.first_name} size={44} />
        </Link>
      </div>
    </nav>
  );
}

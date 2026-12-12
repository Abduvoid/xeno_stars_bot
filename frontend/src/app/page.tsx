"use client";
import { ChevronRight, Headset, Megaphone, Plus, ShieldCheck, Wallet, Zap } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { GiftArt, Logo, PremiumArt, StarArt } from "@/components/Art";
import { Ico } from "@/components/TgEmoji";
import { Avatar } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { openLink, openSupport, tap, tgPhoto } from "@/services/telegram";
import type { PublicSettings, WalletInfo } from "@/types";

const money = (n: number) => n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");

/** Snowdrifts and pines along the bottom of the banner. */
function WinterScene() {
  const pine = (x: number, y: number, s: number) => (
    <path transform={`translate(${x} ${y}) scale(${s})`} fill="#0E2A47" d="M0-34 9-20H4l10 13H7l11 14H-18L-7-7h-7l10-13h-5Z" />
  );
  return (
    <svg aria-hidden viewBox="0 0 360 70" preserveAspectRatio="xMidYMax slice" className="pointer-events-none absolute inset-x-0 bottom-0 h-[70px] w-full">
      {pine(222, 48, 1)}{pine(248, 54, .7)}{pine(336, 40, .85)}
      <path fill="#7FB4DA" opacity=".35" d="M0 56C50 38 96 62 160 52s104-22 200-6v24H0Z" />
      <path fill="#DDF1FF" opacity=".85" d="M0 66c60-14 110 6 180-2s120-16 180-8v14H0Z" />
    </svg>
  );
}

function Hero() {
  return (
    <div className="shine enter enter-1 relative h-[168px] overflow-hidden rounded-[26px] border border-white/[.07]"
      style={{ background: "radial-gradient(120% 140% at 100% 0%, #1E5B8F 0%, #12315A 40%, #0A1426 78%)" }}>
      {/* painted glow (no blur filter) */}
      <div className="pointer-events-none absolute -right-10 top-1/2 h-64 w-64 -translate-y-1/2 rounded-full"
        style={{ background: "radial-gradient(circle, rgba(245,196,81,.42) 0%, rgba(245,196,81,.08) 45%, transparent 70%)" }} />
      {[[18, 22, 0], [62, 14, .7], [84, 70, 1.3], [44, 80, .4], [92, 30, 1.9], [30, 60, 2.2]].map(([x, y, d], i) => (
        <span key={i} className="twinkle absolute h-1 w-1 rounded-full bg-white" style={{ left: `${x}%`, top: `${y}%`, animationDelay: `${d}s` }} />
      ))}
      <WinterScene />
      <div className="absolute -right-3 top-[42%] -translate-y-1/2"><StarArt size={140} className="float" /></div>
      <div className="relative z-[2] flex h-full flex-col justify-between p-5">
        <span className="chip w-fit !border-gold-400/25 !bg-gold-400/10 !text-gold-300"><Zap className="h-3 w-3" />Avtomatik yetkazish</span>
        <div>
          <p className="font-display text-[26px] font-extrabold leading-[1.05] tracking-tight">RMR<br /><span className="gold-text">STARS</span></p>
          <p className="mt-1.5 max-w-[60%] text-[12.5px] leading-snug text-sky-100/75">Stars, Premium va Gift — bir necha soniyada</p>
        </div>
      </div>
    </div>
  );
}

function Product({ href, art, title, note, accent, cls }: { href: string; art: ReactNode; title: string; note: ReactNode; accent: string; cls: string }) {
  return (
    <Link href={href} onClick={tap} className={`card press enter relative flex flex-col overflow-hidden p-4 ${cls}`}>
      <div className="pointer-events-none absolute -right-6 -top-6 h-24 w-24 rounded-full" style={{ background: `radial-gradient(circle, ${accent} 0%, transparent 70%)` }} />
      <div className="flex items-start justify-between">{art}<ChevronRight className="h-4 w-4 text-white/30" /></div>
      <p className="mt-3 font-display text-[16px] font-bold">{title}</p>
      <p className="mt-0.5 text-[12.5px] text-white/55">{note}</p>
    </Link>
  );
}

export default function Home() {
  const { profile } = useAuth();
  const wallet = useAsync(() => api<WalletInfo>("/api/wallet/"));
  const prices = useAsync(() => api<PublicSettings>("/api/public/settings/", { auth: false }));
  const p = prices.data;
  const premiumFrom = p ? [p.premium_3m_price, p.premium_6m_price, p.premium_12m_price, p.premium_1m_price].filter((x): x is number => !!x).sort((a, b) => a - b)[0] : undefined;
  const loading = <span className="inline-block h-3 w-20 rounded skeleton align-middle" />;

  return (
    <div className="space-y-3.5">
      {/* header */}
      <div className="enter flex items-center justify-between pt-1">
        <Logo />
        <div className="flex gap-2">
          {p?.channel_url && <button onClick={() => openLink(p.channel_url)} aria-label="Kanal" className="press flex h-10 w-10 items-center justify-center rounded-full border border-white/[.07] bg-ink-800"><Ico slot="channel" size={20} fallback={<Megaphone className="h-[18px] w-[18px] text-white/80" />} /></button>}
          {p && <button onClick={() => openSupport(p.admin_username)} aria-label="Yordam" className="press flex h-10 w-10 items-center justify-center rounded-full border border-white/[.07] bg-ink-800"><Ico slot="help" size={20} fallback={<Headset className="h-[18px] w-[18px] text-white/80" />} /></button>}
        </div>
      </div>

      {/* greeting + balance */}
      <div className="enter flex items-center justify-between gap-3">
        <Link href="/profile" className="flex min-w-0 items-center gap-2.5">
          <Avatar src={profile?.photo_url || tgPhoto()} name={profile?.first_name} size={42} />
          <div className="min-w-0"><p className="text-[12px] text-white/45">Salom,</p><p className="truncate font-display text-[15px] font-bold">{profile?.first_name || "do'st"}</p></div>
        </Link>
        <Link href="/wallet?topup=1" onClick={tap} className="press flex shrink-0 items-center gap-2 rounded-full border border-white/[.07] bg-ink-800 py-1.5 pl-3.5 pr-1.5">
          <Ico slot="wallet" size={18} fallback={<Wallet className="h-4 w-4 text-emerald-400" />} />
          <span className="font-display text-[15px] font-bold">{wallet.loading ? "…" : wallet.error ? "—" : money(wallet.data!.balance)}</span>
          <span className="text-[12px] text-white/45">so&apos;m</span>
          <span className="flex h-8 w-8 items-center justify-center rounded-full text-ink-950" style={{ background: "linear-gradient(135deg,#FDE9A8,#E5A91F)" }}><Plus className="h-4 w-4" strokeWidth={3} /></span>
        </Link>
      </div>

      <Hero />

      {/* products */}
      <div className="grid grid-cols-2 gap-3">
        <Product href="/stars" cls="enter-2" accent="rgba(245,196,81,.22)"
          art={<Ico slot="star" size={40} fallback={<StarArt size={40} />} />} title="Stars"
          note={prices.loading ? loading : p?.stars_unit_price ? <>1 Star — <b className="text-white/85">{uzs(p.stars_unit_price)}</b></> : "Tez orada"} />
        <Product href="/premium" cls="enter-2" accent="rgba(139,92,246,.28)"
          art={<Ico slot="premium" size={40} fallback={<PremiumArt size={40} />} />} title="Premium"
          note={prices.loading ? loading : premiumFrom ? <><b className="text-white/85">{uzs(premiumFrom)}</b>dan</> : "Tez orada"} />
      </div>
      <Link href="/gifts" onClick={tap} className="card press enter enter-3 relative flex items-center gap-3 overflow-hidden p-4">
        <div className="pointer-events-none absolute -left-6 -top-8 h-24 w-24 rounded-full" style={{ background: "radial-gradient(circle, rgba(96,165,250,.22) 0%, transparent 70%)" }} />
        <Ico slot="gift" size={40} fallback={<GiftArt size={40} />} />
        <div className="flex-1"><p className="font-display text-[16px] font-bold">Gift</p><p className="text-[12.5px] text-white/55">Do&apos;stlaringizga Telegram sovg&apos;alari</p></div>
        <ChevronRight className="h-4 w-4 text-white/30" />
      </Link>

      {/* trust strip */}
      <div className="enter enter-4 grid grid-cols-3 gap-2">
        {[[Zap, "~10 soniya", "yetkazish", "text-gold-400"], [ShieldCheck, "Xavfsiz", "to'lov", "text-emerald-400"], [Headset, "Qo'llab", "quvvatlash", "text-electric-400"]].map(([Icon, a, b, c], i) => {
          const I = Icon as typeof Zap;
          return <div key={i} className="rounded-2xl border border-sky-200/[.14] bg-ink-900/80 px-2 py-3 text-center"><I className={`mx-auto h-5 w-5 ${c}`} /><p className="mt-1.5 text-[12px] font-semibold">{a as string}</p><p className="text-[10.5px] text-white/40">{b as string}</p></div>;
        })}
      </div>

    </div>
  );
}

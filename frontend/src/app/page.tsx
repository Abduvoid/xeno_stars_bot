"use client";
import { ChevronRight, Headset, Megaphone, Plus, ShieldCheck, Wallet, Zap } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { GemStar, GiftArt, Logo, PremiumArt, RewardArt, StarArt } from "@/components/Art";
import { Ico } from "@/components/TgEmoji";
import { Avatar } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { openLink, openSupport, tap, tgPhoto } from "@/services/telegram";
import type { PublicSettings, WalletInfo } from "@/types";

const money = (n: number) => n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");

function Hero() {
  return (
    <div
      className="shine enter enter-1 relative h-[196px] overflow-hidden rounded-[28px]"
      style={{
        background:
          "radial-gradient(80% 110% at 92% 32%, rgba(96,165,250,.26) 0%, transparent 55%)," +
          "radial-gradient(55% 70% at 18% 92%, rgba(139,92,246,.20) 0%, transparent 60%)," +
          "linear-gradient(148deg, rgba(22,44,88,.92) 0%, rgba(7,13,27,.95) 100%)",
        border: "1px solid rgba(255,255,255,.09)",
        boxShadow: "inset 0 1px 0 rgba(255,255,255,.10), 0 24px 64px -18px rgba(0,0,0,.9)",
      }}
    >
      {/* bottom aurora */}
      <div
        className="pointer-events-none absolute bottom-0 left-0 right-0 h-28"
        style={{ background: "linear-gradient(0deg, rgba(37,99,235,.14) 0%, transparent 100%)" }}
      />
      {/* gold glow behind star */}
      <div
        className="pointer-events-none absolute -right-8 top-[42%] h-80 w-80 -translate-y-1/2 rounded-full"
        style={{ background: "radial-gradient(circle, rgba(245,196,81,.55) 0%, rgba(245,196,81,.14) 36%, transparent 62%)" }}
      />
      {/* twinkling particles */}
      {[[17,20,0],[61,13,.7],[85,68,1.3],[43,78,.4],[91,28,1.9],[29,57,2.4],[71,45,3.1],[52,32,1.6]].map(([x,y,d],i) => (
        <span key={i} className="twinkle absolute rounded-full bg-white"
          style={{ left:`${x}%`, top:`${y}%`, animationDelay:`${d}s`,
            width: i % 3 === 0 ? 1.5 : 1, height: i % 3 === 0 ? 1.5 : 1, opacity: .75 }} />
      ))}
      {/* star art */}
      <div className="absolute -right-4 top-[37%] -translate-y-1/2">
        <StarArt size={130} className="float" />
      </div>
      <div className="relative z-[2] flex h-full flex-col justify-between p-5">
        <span className="chip w-fit !border-gold-400/30 !bg-gold-400/[.08] !text-gold-200 !text-[11px] gap-1">
          <Zap className="h-3 w-3 text-gold-400" />Avtomatik yetkazish
        </span>
        <div>
          <p className="font-display text-[30px] font-extrabold leading-[1.01] tracking-tight">
            RMR<br /><span className="gold-text">STARS</span>
          </p>
          <p className="mt-2 max-w-[56%] text-[12px] leading-relaxed text-sky-100/60">
            Stars, Premium va Gift — bir necha soniyada
          </p>
        </div>
      </div>
    </div>
  );
}

function Product({ href, art, title, note, accent, accentBot, cls }: {
  href: string; art: ReactNode; title: string; note: ReactNode;
  accent: string; accentBot: string; cls: string;
}) {
  return (
    <Link href={href} onClick={tap}
      className={`press enter relative flex flex-col overflow-hidden rounded-[22px] border border-white/[.08] p-4 ${cls}`}
      style={{
        background: "linear-gradient(180deg, rgba(17,30,55,.86) 0%, rgba(9,16,31,.92) 100%)",
        boxShadow: "inset 0 1px 0 rgba(255,255,255,.08), 0 16px 36px -22px rgba(0,0,0,.9)",
      }}
    >
      {/* top-right corner glow */}
      <div className="pointer-events-none absolute -right-5 -top-5 h-28 w-28 rounded-full"
        style={{ background: `radial-gradient(circle, ${accent} 0%, transparent 70%)` }} />
      {/* bottom tint */}
      <div className="pointer-events-none absolute bottom-0 left-0 right-0 h-20 rounded-b-[22px]"
        style={{ background: `linear-gradient(0deg, ${accentBot} 0%, transparent 100%)` }} />
      <div className="relative z-[1] flex items-start justify-between">
        {art}
        <ChevronRight className="h-4 w-4 text-white/22" />
      </div>
      <div className="relative z-[1]">
        <p className="mt-3 font-display text-[17px] font-bold">{title}</p>
        <p className="mt-0.5 text-[12px] text-white/55">{note}</p>
      </div>
    </Link>
  );
}

export default function Home() {
  const { profile } = useAuth();
  const wallet    = useAsync(() => api<WalletInfo>("/api/wallet/"));
  const prices    = useAsync(() => api<PublicSettings>("/api/public/settings/", { auth: false }));
  const p         = prices.data;
  const premiumFrom = p
    ? [p.premium_3m_price, p.premium_6m_price, p.premium_12m_price, p.premium_1m_price]
        .filter((x): x is number => !!x).sort((a, b) => a - b)[0]
    : undefined;
  const loading = <span className="inline-block h-3 w-20 rounded skeleton align-middle" />;

  return (
    <div className="space-y-3.5">

      {/* ── top bar ── */}
      <div className="enter flex items-center justify-between pt-1">
        <Logo />
        <div className="flex gap-2">
          {p?.channel_url && (
            <button onClick={() => openLink(p.channel_url)} aria-label="Kanal"
              className="press flex h-10 w-10 items-center justify-center rounded-full border border-white/[.07] bg-ink-800">
              <Ico slot="channel" size={20} fallback={<Megaphone className="h-[18px] w-[18px] text-white/80" />} />
            </button>
          )}
          {p && (
            <button onClick={() => openSupport(p.admin_username)} aria-label="Yordam"
              className="press flex h-10 w-10 items-center justify-center rounded-full border border-white/[.07] bg-ink-800">
              <Ico slot="help" size={20} fallback={<Headset className="h-[18px] w-[18px] text-white/80" />} />
            </button>
          )}
        </div>
      </div>

      {/* ── greeting + balance ── */}
      <div className="enter flex items-center justify-between gap-3">
        <Link href="/profile" className="flex min-w-0 items-center gap-2.5 press">
          <Avatar src={profile?.photo_url || tgPhoto()} name={profile?.first_name} size={44} />
          <div className="min-w-0">
            <p className="text-[11.5px] text-white/40">Salom,</p>
            <p className="truncate font-display text-[16px] font-bold">{profile?.first_name || "do'st"}</p>
          </div>
        </Link>
        <Link href="/wallet?topup=1" onClick={tap}
          className="press flex shrink-0 items-center gap-2 rounded-full border border-gold-400/30 bg-ink-800 py-1.5 pl-3.5 pr-1.5"
          style={{ boxShadow: "0 0 22px -8px rgba(245,196,81,.28), inset 0 1px 0 rgba(245,196,81,.08)" }}>
          <Ico slot="wallet" size={18} fallback={<Wallet className="h-4 w-4 text-emerald-400" />} />
          <span className="font-display text-[15px] font-bold">
            {wallet.loading ? "…" : wallet.error ? "—" : money(wallet.data!.balance)}
          </span>
          <span className="text-[12px] text-white/40">so&apos;m</span>
          <span className="flex h-8 w-8 items-center justify-center rounded-full text-ink-950"
            style={{ background: "linear-gradient(135deg,#FDE9A8,#E5A91F)" }}>
            <Plus className="h-4 w-4" strokeWidth={3} />
          </span>
        </Link>
      </div>

      <Hero />

      {/* ── product cards ── */}
      <div className="grid grid-cols-2 gap-3">
        <Product href="/stars" cls="enter-2"
          accent="rgba(245,196,81,.28)" accentBot="rgba(245,196,81,.07)"
          art={<Ico slot="star" size={44} fallback={<StarArt size={44} />} />}
          title="Stars"
          note={prices.loading ? loading : p?.stars_unit_price
            ? <>1 Star — <b className="text-gold-300">{uzs(p.stars_unit_price)}</b></>
            : "Tez orada"} />
        <Product href="/premium" cls="enter-2"
          accent="rgba(139,92,246,.32)" accentBot="rgba(139,92,246,.08)"
          art={<Ico slot="premium" size={44} fallback={<PremiumArt size={44} />} />}
          title="Premium"
          note={prices.loading ? loading : premiumFrom
            ? <><b className="text-electric-300">{uzs(premiumFrom)}</b>dan</>
            : "Tez orada"} />
      </div>

      {/* ── gift banner ── */}
      <Link href="/gifts" onClick={tap}
        className="press enter enter-3 relative flex items-center gap-3.5 overflow-hidden rounded-[22px] border border-white/[.08] p-4"
        style={{
          background: "linear-gradient(135deg, rgba(17,30,55,.88) 0%, rgba(9,16,31,.93) 100%)",
          boxShadow: "inset 0 1px 0 rgba(255,255,255,.07), 0 16px 36px -22px rgba(0,0,0,.9)",
        }}>
        <div className="pointer-events-none absolute -left-6 -top-8 h-36 w-36 rounded-full"
          style={{ background: "radial-gradient(circle, rgba(96,165,250,.22) 0%, transparent 70%)" }} />
        <div className="pointer-events-none absolute bottom-0 right-0 h-24 w-36"
          style={{ background: "radial-gradient(ellipse at 100% 100%, rgba(167,139,250,.14) 0%, transparent 70%)" }} />
        <Ico slot="gift" size={44} fallback={<GiftArt size={44} />} />
        <div className="relative z-[1] flex-1">
          <p className="font-display text-[17px] font-bold">Gift</p>
          <p className="text-[12px] text-white/55">Do&apos;stlaringizga Telegram sovg&apos;alari</p>
        </div>
        <ChevronRight className="relative z-[1] h-4 w-4 text-white/28" />
      </Link>

      {/* ── invite friends ── */}
      <Link href="/invite" onClick={tap}
        className="press shine enter enter-3 relative flex items-center gap-3.5 overflow-hidden rounded-[22px] border border-gold-400/30 p-4"
        style={{
          background: "radial-gradient(70% 150% at 0% 50%, rgba(168,85,247,.38) 0%, transparent 70%), radial-gradient(60% 140% at 100% 0%, rgba(245,196,81,.20) 0%, transparent 70%), linear-gradient(135deg, #1B1240 0%, #0C1327 100%)",
          boxShadow: "inset 0 1px 0 rgba(255,255,255,.09), 0 16px 36px -22px rgba(0,0,0,.9)",
        }}>
        <RewardArt size={54} />
        <div className="relative z-[2] min-w-0 flex-1">
          <p className="font-display text-[17px] font-bold">Do&apos;st taklif qiling,<br /><span className="gold-text">gift oling</span></p>
          <p className="mt-0.5 text-[12px] text-white/60">Do&apos;stlaringiz xarid qilsa, sovg&apos;a sizga</p>
        </div>
        <GemStar size={20} className="twinkle absolute right-9 top-2.5" />
        <ChevronRight className="relative z-[2] h-4 w-4 shrink-0 text-white/40" />
      </Link>

      {/* ── trust strip ── */}
      <div className="enter enter-4 grid grid-cols-3 gap-2.5">
        {[
          { Icon: Zap,         label: "~10 soniya", sub: "yetkazish",   bg: "rgba(245,196,81,.12)",  ic: "text-gold-400"     },
          { Icon: ShieldCheck, label: "Xavfsiz",    sub: "to'lov",      bg: "rgba(52,211,153,.10)",  ic: "text-emerald-400"  },
          { Icon: Headset,     label: "Qo'llab",    sub: "quvvatlash",  bg: "rgba(167,139,250,.10)", ic: "text-electric-400" },
        ].map(({ Icon, label, sub, bg, ic }, i) => (
          <div key={i} className="rounded-2xl border border-sky-200/[.08] bg-ink-900/70 px-2 py-3.5 text-center">
            <div className="mx-auto mb-2 flex h-9 w-9 items-center justify-center rounded-full" style={{ background: bg }}>
              <Icon className={`h-[18px] w-[18px] ${ic}`} />
            </div>
            <p className="text-[12px] font-semibold">{label}</p>
            <p className="mt-0.5 text-[10.5px] text-white/40">{sub}</p>
          </div>
        ))}
      </div>

    </div>
  );
}

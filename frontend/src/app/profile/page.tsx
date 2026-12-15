"use client";
import { ChevronRight, Headset, Megaphone, ReceiptText, Trophy, Wallet } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { RewardArt, StarArt } from "@/components/Art";
import { Ico } from "@/components/TgEmoji";
import { Avatar, CopyButton } from "@/components/ui";
import { MyNfts } from "@/features/market/MyNfts";
import { Winter } from "@/features/market/ui";
import { useAsync } from "@/hooks/useAsync";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { dateTime, uzs } from "@/services/format";
import { openLink, openSupport, tgPhoto } from "@/services/telegram";
import type { Order, PublicSettings, WalletInfo } from "@/types";

function Item({ icon, title, sub, href, onClick }: { icon: ReactNode; title: string; sub?: string; href?: string; onClick?: () => void }) {
  const body = (<>
    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/[.05]">{icon}</span>
    <span className="flex-1"><span className="block text-[14.5px] font-semibold">{title}</span>{sub && <span className="block text-[12px] text-white/45">{sub}</span>}</span>
    <ChevronRight className="h-4 w-4 text-white/25" />
  </>);
  const cls = "press flex w-full items-center gap-3 px-3.5 py-3 text-left";
  return href ? <Link href={href} className={cls}>{body}</Link> : <button onClick={onClick} className={cls}>{body}</button>;
}

export default function ProfilePage() {
  const { profile } = useAuth();
  const wallet = useAsync(() => api<WalletInfo>("/api/wallet/"));
  const orders = useAsync(() => api<Order[]>("/api/orders/"));
  const s = useAsync(() => api<PublicSettings>("/api/public/settings/", { auth: false }));
  if (!profile) return null;
  const done = orders.data?.filter((o) => o.status === "completed") ?? [];
  const stars = done.reduce((n, o) => n + (o.kind === "stars" ? o.quantity ?? 0 : 0), 0);
  const spent = done.reduce((n, o) => n + o.total_price, 0);

  return (
    <div className="space-y-3.5">
      <div className="card enter relative overflow-hidden p-5 text-center" style={{ background: "radial-gradient(100% 120% at 50% 0%, rgba(139,92,246,.22) 0%, #101B30 60%)" }}>
        <div className="mx-auto w-fit"><Avatar src={profile.photo_url || tgPhoto()} name={profile.first_name} size={76} /></div>
        <h1 className="mt-3 font-display text-[19px] font-bold">{profile.first_name || "Foydalanuvchi"}</h1>
        {profile.tg_username && <p className="text-[13px] text-white/50">@{profile.tg_username}</p>}
        <div className="mt-3 flex items-center justify-center gap-2">
          <span className="chip">ID: {profile.telegram_id}</span>
          <CopyButton value={String(profile.telegram_id)} label="" />
        </div>
      </div>

      <Link href="/wallet" className="card press enter enter-1 flex items-center justify-between p-4" style={{ background: "linear-gradient(135deg, rgba(245,196,81,.14), #101B30 60%)" }}>
        <div><p className="label">Balans</p>
          <p className="gold-text mt-1 text-[26px] leading-none">{wallet.loading ? "…" : wallet.error ? "—" : uzs(wallet.data!.balance)}</p></div>
        <span className="btn-primary !px-4 !py-2.5 text-[13px]">To&apos;ldirish</span>
      </Link>

      <div className="enter enter-2 grid grid-cols-3 gap-2">
        {[["Xaridlar", orders.loading ? "…" : String(done.length)], ["Stars", orders.loading ? "…" : String(stars)], ["Sarflangan", orders.loading ? "…" : uzs(spent).replace(" so'm", "")]].map(([k, v]) => (
          <div key={k} className="rounded-2xl border border-white/[.05] bg-ink-900 px-2 py-3 text-center">
            <p className="flex items-center justify-center gap-1 font-display text-[16px] font-bold">{k === "Stars" && <StarArt size={14} />}{v}</p>
            <p className="mt-0.5 text-[11px] text-white/45">{k}</p></div>))}
      </div>

      <Winter>
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-display text-[16px] font-bold">Mening NFT&apos;larim</h2>
          <Link href="/market" className="rounded-full bg-sky-300 px-3.5 py-1.5 text-[12.5px] font-bold text-slate-900">NFT bozor</Link>
        </div>
        <MyNfts />
      </Winter>

      <div className="card enter enter-3 divide-y divide-white/[.05] overflow-hidden">
        <Item href="/invite" title="Do'st taklif qilish" sub="Do'stlaringiz xarid qilsa, gift sizga" icon={<Ico slot="invite" size={22} fallback={<RewardArt size={24} />} />} />
        <Item href="/orders" title="Buyurtmalarim" sub="Barcha xaridlar tarixi" icon={<Ico slot="orders" size={22} fallback={<ReceiptText className="h-5 w-5 text-sky-300" />} />} />
        <Item href="/wallet" title="Hamyon" sub="To'ldirish va tranzaksiyalar" icon={<Ico slot="wallet" size={22} fallback={<Wallet className="h-5 w-5 text-emerald-300" />} />} />
        <Item href="/top" title="Reyting" sub="Top xaridorlar" icon={<Ico slot="top" size={22} fallback={<Trophy className="h-5 w-5 text-gold-400" />} />} />
        {s.data?.channel_url && <Item onClick={() => openLink(s.data!.channel_url)} title="Kanal" sub="Yangiliklar va isbotlar" icon={<Ico slot="channel" size={22} fallback={<Megaphone className="h-5 w-5 text-electric-300" />} />} />}
        {s.data && <Item onClick={() => openSupport(s.data!.admin_username)} title="Yordam" sub="Admin bilan bog'lanish" icon={<Ico slot="help" size={22} fallback={<Headset className="h-5 w-5 text-rose-300" />} />} />}
      </div>
      <p className="text-center text-[11.5px] text-white/30">A&apos;zo bo&apos;lgan sana: {dateTime(profile.date_joined)}</p>
    </div>
  );
}

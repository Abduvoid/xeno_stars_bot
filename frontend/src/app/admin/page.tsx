"use client";
import { AlertTriangle, ChevronRight, Gem, Gift, Star, TrendingDown, TrendingUp, Users, Wallet, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ActionDialog, Chips, costDialog, orderTitle, type DialogSpec } from "@/components/admin";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import type { Funds, Stats } from "@/types";

type Period = "1" | "7" | "30" | "all";
const PERIODS: [Period, string][] = [["1", "Bugun"], ["7", "7 kun"], ["30", "30 kun"], ["all", "Hammasi"]];
const KINDS: ["stars" | "premium" | "gift", string, LucideIcon, string][] = [
  ["stars", "Stars", Star, "bg-gold-400/15 text-gold-300"], ["premium", "Premium", Gem, "bg-electric-600/25 text-electric-400"], ["gift", "Gift", Gift, "bg-rose-500/15 text-rose-300"],
];
const signed = (n: number) => (n > 0 ? `+${uzs(n)}` : uzs(n));
const day = (iso: string) => iso.slice(8, 10) + "." + iso.slice(5, 7);

function Line({ label, value, tone = "" }: { label: string; value: string; tone?: string }) {
  return <div className="flex items-baseline justify-between gap-3 text-sm"><span className="text-white/60">{label}</span><span className={`whitespace-nowrap font-medium tabular-nums ${tone}`}>{value}</span></div>;
}

/** Profit and exactly how it was worked out. */
function ProfitCard({ p }: { p: Stats["profit"] }) {
  const pct = p.sales > 0 ? Math.round((p.net / p.sales) * 1000) / 10 : null;
  const loss = p.net < 0;
  const Icon = loss ? TrendingDown : TrendingUp;
  return (
    <section className="glass border-gold-400/25 p-5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm text-white/65">Sof foyda</p>
        {pct !== null && <span className={`flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${loss ? "bg-rose-500/15 text-rose-300" : "bg-emerald-500/15 text-emerald-300"}`}><Icon className="h-3.5 w-3.5" />{pct}%</span>}
      </div>
      <p className={`mt-1 font-display text-[30px] font-bold leading-tight tabular-nums ${loss ? "text-rose-300" : "gold-text"}`}>{uzs(p.net)}</p>
      <div className="mt-4 space-y-2 border-t border-white/10 pt-3">
        <Line label="Savdo (tannarxi ma'lum)" value={uzs(p.sales)} />
        <Line label="Tannarx" value={p.cost ? `−${uzs(p.cost)}` : uzs(0)} />
        {p.referral_gifts > 0 && <Line label="Referal sovg'alari" value={`−${uzs(p.referral_gifts)}`} />}
        {p.nft_fees > 0 && <Line label="NFT komissiyasi" value={`+${uzs(p.nft_fees)}`} />}
      </div>
    </section>
  );
}

function Tile({ label, value, hint }: { label: string; value: ReactNode; hint: string }) {
  return (
    <div className="glass p-4">
      <p className="text-xs text-white/60">{label}</p>
      <p className="mt-1 text-[17px] font-semibold leading-tight tabular-nums">{value}</p>
      <p className="mt-1 text-[11px] text-white/50">{hint}</p>
    </div>
  );
}

/** Shown only when there is something to do. */
function Todo({ d, onCost }: { d: Stats; onCost: (o: Stats["profit"]["missing"]["orders"][number]) => void }) {
  const manual = d.orders.by_status.manual_processing, checks = d.deposits.under_review, miss = d.profit.missing;
  if (!manual && !checks && !miss.count) return null;
  const row = "press flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm";
  return (
    <section className="glass divide-y divide-white/5 border-amber-400/30">
      <p className="flex items-center gap-2 px-4 py-3 text-sm font-semibold text-amber-200"><AlertTriangle className="h-4 w-4" />E&apos;tibor kerak</p>
      {manual > 0 && <Link href="/admin/orders" className={row}><span>{manual} ta buyurtma qo&apos;lda yetkazishni kutyapti</span><ChevronRight className="h-4 w-4 shrink-0 text-white/40" /></Link>}
      {checks > 0 && <Link href="/admin/deposits" className={row}><span>{checks} ta chek tekshiruvni kutyapti</span><ChevronRight className="h-4 w-4 shrink-0 text-white/40" /></Link>}
      {miss.orders.map((o) => (
        <button key={o.id} className={row} onClick={() => onCost(o)}>
          <span className="min-w-0"><span className="block truncate">{orderTitle(o)} → @{o.recipient_username}</span><span className="text-xs text-white/55">{uzs(o.total_price)} · foydaga hali qo&apos;shilmagan</span></span>
          <span className="shrink-0 rounded-lg bg-amber-400/15 px-2.5 py-1.5 text-xs font-medium text-amber-200">Tannarx kiritish</span>
        </button>
      ))}
      {miss.count > miss.orders.length && <p className="px-4 py-2 text-xs text-white/50">Yana {miss.count - miss.orders.length} ta</p>}
    </section>
  );
}

function Chart({ series }: { series: Stats["series"] }) {
  if (series.length < 2) return null;
  const size = Math.ceil(series.length / 31);  // long periods: several days per bar
  const bars: { from: string; to: string; sales: number; profit: number }[] = [];
  for (let i = 0; i < series.length; i += size) {
    const part = series.slice(i, i + size);
    bars.push({ from: part[0].date, to: part[part.length - 1].date, sales: part.reduce((a, x) => a + x.sales, 0), profit: part.reduce((a, x) => a + x.profit, 0) });
  }
  const max = Math.max(1, ...bars.map((b) => b.sales));
  return (
    <section className="glass p-4">
      <div className="mb-3 flex items-center justify-between text-xs"><p className="font-semibold text-white/85">{size > 1 ? `Savdo (har ustun ${size} kun)` : "Kunlik savdo"}</p>
        <p className="flex gap-3 text-white/60"><span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-sm bg-electric-600" />Savdo</span><span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-sm bg-gold-400" />Foyda</span></p></div>
      <div className="flex h-32 items-end gap-[3px] border-b border-white/10">
        {bars.map((b) => (
          <div key={b.from} title={`${day(b.from)}${size > 1 ? `–${day(b.to)}` : ""}: savdo ${uzs(b.sales)}, foyda ${uzs(b.profit)}`} className="relative flex h-full flex-1 items-end">
            <div className="w-full rounded-t bg-electric-600" style={{ height: `${b.sales ? Math.max(4, (b.sales / max) * 100) : 0}%` }} />
            {b.profit > 0 && <div className="absolute inset-x-0 bottom-0 bg-gold-400" style={{ height: `${Math.max(2, (b.profit / max) * 100)}%` }} />}
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-[11px] text-white/50"><span>{day(bars[0].from)}</span><span>eng yuqori: {uzs(max === 1 ? 0 : max)}</span><span>{day(bars[bars.length - 1].to)}</span></div>
    </section>
  );
}

function FundsCard() {
  const f = useAsync(() => api<Funds>("/api/admin/funds/"));
  if (f.loading && !f.data) return <Skeleton className="h-24" />;
  if (f.error || !f.data) return null;
  const { ton, stars_left, bot_stars } = f.data;
  const low = "text-amber-300";
  return (
    <section className="glass space-y-2.5 p-4">
      <p className="flex items-center gap-2 text-sm font-semibold"><Wallet className="h-4 w-4 text-gold-300" />Yetkazish uchun zaxira</p>
      <Line label="TON hamyon (Stars, Premium)" value={ton === null ? "o'qib bo'lmadi" : `${Math.round(ton * 100) / 100} TON`} />
      {stars_left !== null && <Line label="Shunga yetadi" value={`≈ ${stars_left} Stars`} tone={stars_left < 500 ? low : ""} />}
      <Line label="Bot balansi (Gift)" value={bot_stars === null ? "o'qib bo'lmadi" : `${bot_stars} Stars`} tone={bot_stars !== null && bot_stars < 15 ? low : ""} />
    </section>
  );
}

export default function AdminStats() {
  const toast = useToast();
  const [days, setDays] = useState<Period>("30");
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const s = useAsync(() => api<Stats>(`/api/admin/stats/?days=${days}`), [days]);
  const d = s.data;
  return (
    <div className="space-y-3">
      <Chips value={days} options={PERIODS} onChange={setDays} />
      {s.loading && !d ? <><Skeleton className="h-48" /><Skeleton className="h-24" /><Skeleton className="h-40" /></>
        : s.error ? <ErrorState text="Statistika yuklanmadi" onRetry={s.reload} />
        : d && (
          <>
            <ProfitCard p={d.profit} />
            <Todo d={d} onCost={(o) => setDialog(costDialog(o, () => { toast("ok", "Tannarx saqlandi"); s.reload(); }))} />
            <div className="grid grid-cols-2 gap-3">
              <Tile label="Umumiy savdo" value={uzs(d.orders.sales)} hint={`${d.orders.completed} ta buyurtma`} />
              <Tile label="O'rtacha buyurtma" value={uzs(d.orders.completed ? d.orders.sales / d.orders.completed : 0)} hint={`${d.users.buyers} ta xaridor`} />
            </div>
            <Chart series={d.series} />
            <section className="glass divide-y divide-white/5">
              {KINDS.map(([k, label, Icon, tone]) => {
                const v = d.orders.by_kind[k];
                const unknown = v.profit === 0 && d.profit.missing.orders.some((o) => o.kind === k);
                return (
                  <div key={k} className="flex items-center gap-3 px-4 py-3">
                    <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${tone}`}><Icon className="h-[18px] w-[18px]" /></span>
                    <div className="flex-1"><p className="text-sm font-medium">{label}</p><p className="text-xs text-white/55">{v.count} ta buyurtma</p></div>
                    <div className="text-right tabular-nums"><p className="text-sm font-semibold">{uzs(v.sales)}</p><p className={`text-xs ${v.profit > 0 ? "text-emerald-300" : v.profit < 0 ? "text-rose-300" : "text-white/50"}`}>{unknown ? "tannarxi kiritilmagan" : `foyda ${signed(v.profit)}`}</p></div>
                  </div>
                );
              })}
            </section>
            <section className="glass space-y-2.5 p-4">
              <p className="text-sm font-semibold">Pul harakati</p>
              <Line label={`Kartaga tushgan (${d.deposits.approved_count} ta)`} value={uzs(d.deposits.approved_sum)} />
              {d.wallets.adjusted !== 0 && <Line label="Admin qo'lda qo'shgan" value={uzs(d.wallets.adjusted)} />}
              <Line label="Mijozlar balansida (hozir)" value={uzs(d.wallets.total_balance)} />
            </section>
            <FundsCard />
            <Link href="/admin/users" className="glass press flex items-center gap-3 p-4">
              <Users className="h-5 w-5 text-electric-400" /><span className="flex-1 text-sm">Foydalanuvchilar</span>
              <span className="text-right"><b className="block text-sm tabular-nums">{d.users.total}</b><span className="text-xs text-emerald-300">+{d.users.new} yangi</span></span>
              <ChevronRight className="h-4 w-4 text-white/40" />
            </Link>
          </>
        )}
      <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
    </div>
  );
}

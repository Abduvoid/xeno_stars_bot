"use client";
import { Trophy } from "lucide-react";
import { Ico } from "@/components/TgEmoji";
import { TrophyArt } from "@/components/Art";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { uzs } from "@/services/format";

type Row = { rank: number; name: string; spent: number; orders: number; stars: number; me: boolean };
type Board = { top: Row[]; me: Row | null; total_buyers: number; totals?: { buyers: number; orders: number; spent: number; stars: number } };

// premium emoji from /theme (same slots as the bot), plain emoji as fallback
const MEDAL: Record<number, [string, string]> = { 1: ["gold", "🥇"], 2: ["silver", "🥈"], 3: ["bronze", "🥉"] };

function Line({ r }: { r: Row }) {
  return (
    <div className={`card enter flex items-center gap-3 p-3 ${r.me ? "!border-gold-400/50" : ""}`}>
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/5 text-lg font-bold">
        {MEDAL[r.rank] ? <Ico slot={MEDAL[r.rank][0]} size={24} fallback={MEDAL[r.rank][1]} /> : <span className="text-sm text-white/70">{r.rank}</span>}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold">{r.name}{r.me && <span className="text-gold-400"> (siz)</span>}</p>
        <p className="text-xs text-white/50">{r.orders} ta xarid{r.stars ? <> · {r.stars} <Ico slot="star" size={12} fallback="⭐" /></> : ""}</p>
      </div>
      <p className="shrink-0 font-semibold text-gold-400">{uzs(r.spent)}</p>
    </div>
  );
}

export default function TopPage() {
  const b = useAsync(() => api<Board>("/api/leaderboard/"));
  const meOutside = b.data?.me && !b.data.top.some((r) => r.me) ? b.data.me : null;
  return (
    <div className="space-y-3">
      <div className="card shine enter relative flex items-center gap-4 overflow-hidden p-4" style={{ background: "radial-gradient(120% 160% at 100% 0%, rgba(245,196,81,.18) 0%, #101B30 55%)" }}>
        <Ico slot="top" size={58} fallback={<TrophyArt size={58} className="float" />} />
        <div className="relative z-[2]"><h1 className="font-display text-[20px] font-bold leading-tight">Top <span className="gold-text">xaridorlar</span></h1><p className="mt-0.5 text-[13px] text-white/55">Bajarilgan buyurtmalar bo&apos;yicha</p></div>
      </div>
      {b.loading ? <Skeleton /> : b.error ? <ErrorState text="Yuklanmadi" onRetry={b.reload} /> :
        !b.data!.top.length ? <EmptyState title="Hali hech kim xarid qilmagan" hint="Birinchi xaridni qiling va reytingga chiqing!" /> : (
          <>
            {b.data!.totals && (
              <div className="card grid grid-cols-3 gap-2 p-3 text-center">
                <div><p className="text-lg font-bold">{b.data!.totals.buyers}</p><p className="text-[11px] text-white/50">Xaridorlar</p></div>
                <div><p className="text-lg font-bold">{b.data!.totals.orders}</p><p className="text-[11px] text-white/50">Buyurtmalar</p></div>
                <div><p className="text-lg font-bold text-gold-400">{b.data!.totals.stars} <Ico slot="star" size={16} fallback="⭐" /></p><p className="text-[11px] text-white/50">Stars</p></div>
              </div>
            )}
            {b.data!.top.map((r) => <Line key={r.rank} r={r} />)}
            {meOutside && (<><p className="flex items-center gap-1 pt-2 text-xs text-white/50"><Trophy className="h-3 w-3" /> Sizning o'rningiz</p><Line r={meOutside} /></>)}
          </>
        )}
    </div>
  );
}

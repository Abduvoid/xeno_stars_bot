"use client";
import { useState } from "react";
import { Chips, Stat } from "@/components/admin";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import type { Stats } from "@/types";

const PERIODS: ["1" | "7" | "30" | "90", string][] = [["1", "Bugun"], ["7", "7 kun"], ["30", "30 kun"], ["90", "90 kun"]];
const KIND: Record<string, string> = { stars: "Stars", gift: "Gift", premium: "Premium" };

function SalesChart({ series }: { series: Stats["series"] }) {
  const max = Math.max(1, ...series.map((d) => d.sales));
  if (series.length < 2) return null;
  return (
    <div className="glass p-4">
      <p className="mb-3 text-xs text-white/55">Kunlik savdo (bajarilgan buyurtmalar)</p>
      <div className="flex h-28 items-end gap-[2px]">
        {series.map((d) => (
          <div key={d.date} title={`${d.date}: ${uzs(d.sales)} · ${d.orders} buyurtma`} className="flex-1 rounded-t bg-gradient-to-t from-electric-600 to-gold-400"
            style={{ height: `${Math.max(d.sales ? 4 : 1, (d.sales / max) * 100)}%`, opacity: d.sales ? 1 : 0.25 }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[10px] text-white/40"><span>{series[0].date}</span><span>{series[series.length - 1].date}</span></div>
    </div>
  );
}

export default function AdminStats() {
  const [days, setDays] = useState<"1" | "7" | "30" | "90">("30");
  const s = useAsync(() => api<Stats>(`/api/admin/stats/?days=${days}`), [days]);
  const d = s.data;
  return (
    <div className="space-y-3">
      <Chips value={days} options={PERIODS} onChange={setDays} />
      {s.loading && !d ? <div className="grid grid-cols-2 gap-3">{[...Array(6)].map((_, i) => <Skeleton key={i} />)}</div>
        : s.error ? <ErrorState text="Statistika yuklanmadi" onRetry={s.reload} />
        : d && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Stat label="Savdo" value={uzs(d.orders.sales)} hint={`${d.orders.completed} ta bajarildi · foyda emas`} tone="gold" />
              <Stat label="Tasdiqlangan depozit" value={uzs(d.deposits.approved_sum)} hint={`${d.deposits.approved_count} ta`} />
              <Stat label="Chek tekshiruvda" value={d.deposits.under_review} hint={`${d.deposits.pending} ta chek kutilmoqda`} tone={d.deposits.under_review ? "warn" : "default"} href="/admin/deposits" />
              <Stat label="Qo'lda bajarish navbati" value={d.orders.by_status.manual_processing} hint={`${d.orders.by_status.processing} ta jarayonda`} tone={d.orders.by_status.manual_processing ? "warn" : "default"} href="/admin/orders" />
              <Stat label="Band qilingan mablag'" value={uzs(d.orders.held)} hint="Yakunlanmagan buyurtmalar" />
              <Stat label="Qaytarilgan" value={uzs(d.orders.refunded)} hint="Bajarilmagan buyurtmalar" />
              <Stat label="Foydalanuvchilar" value={d.users.total} hint={`+${d.users.new} yangi · ${d.users.blocked} bloklangan`} href="/admin/users" />
              <Stat label="Hamyonlardagi jami balans" value={uzs(d.wallets.total_balance)} hint="Mijozlar oldidagi majburiyat" />
            </div>
            <SalesChart series={d.series} />
            <div className="glass divide-y divide-white/5">
              {Object.entries(d.orders.by_kind).map(([k, v]) => (
                <div key={k} className="flex justify-between px-4 py-3 text-sm"><span>{KIND[k] ?? k}</span><span className="text-white/70">{v.count} ta · {uzs(v.sales)}</span></div>
              ))}
            </div>
          </>
        )}
    </div>
  );
}

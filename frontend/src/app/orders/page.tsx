"use client";
import Link from "next/link";
import { GiftArt, PremiumArt, StarArt } from "@/components/Art";
import { orderTitle } from "@/components/OrderDone";
import { EmptyState, ErrorState, PageTitle, Skeleton, StatusBadge } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { dateTime, uzs } from "@/services/format";
import type { Order } from "@/types";

export default function OrdersPage() {
  const o = useAsync(() => api<Order[]>("/api/orders/"));
  return (
    <div className="space-y-2.5">
      <PageTitle sub="Barcha xaridlaringiz">Buyurtmalar</PageTitle>
      {o.loading ? <><Skeleton className="h-[72px]" /><Skeleton className="h-[72px]" /><Skeleton className="h-[72px]" /></> :
        o.error ? <ErrorState text="Yuklanmadi" onRetry={o.reload} /> :
        !o.data!.length ? <EmptyState title="Hali buyurtmalar yo'q" hint="Birinchi xaridingizni qiling!" action={<Link href="/stars" className="btn-primary mt-3 !py-2.5 text-sm">Stars olish</Link>} /> :
        o.data!.map((x, i) => (
          <div key={x.id} className={`card enter flex items-center gap-3 p-3 ${i < 4 ? `enter-${i + 1}` : ""}`}>
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-ink-900">
              {x.kind === "stars" ? <StarArt size={26} /> : x.kind === "premium" ? <PremiumArt size={26} /> : <GiftArt size={26} />}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14.5px] font-semibold">{orderTitle(x)} <span className="font-normal text-white/45">→ @{x.recipient_username}</span></p>
              <p className="text-[12px] text-white/45">{uzs(x.total_price)} · {dateTime(x.created_at)}</p>
              {x.status === "failed" && <p className="text-[12px] text-rose-300">Pul hisobingizga qaytarildi</p>}
            </div>
            <StatusBadge status={x.status} />
          </div>))}
    </div>
  );
}

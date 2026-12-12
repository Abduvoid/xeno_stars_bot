"use client";
import { useState } from "react";
import { ActionDialog, adminErr, SuperOnly, type DialogSpec } from "@/components/admin";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { openLink } from "@/services/telegram";
import { STATUS_LABEL, type Listing, type Withdrawal } from "@/features/market/types";

function Market() {
  const s = useAsync(() => api<{ listings: Listing[]; withdrawals: Withdrawal[] }>("/api/admin/market/"));
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  if (s.loading && !s.data) return <Skeleton className="h-60" />;
  if (s.error || !s.data) return <ErrorState text={adminErr(s.error)} onRetry={s.reload} />;
  const ask = (title: string, text: string, path: string, danger = false) =>
    setDialog({ title, text, confirm: "Tasdiqlash", danger, run: async () => { await api(path, { method: "POST" }); s.reload(); } });
  return (
    <div className="space-y-4">
      <section className="glass space-y-3 p-4">
        <h2 className="font-semibold">Pul yechish so&apos;rovlari</h2>
        {!s.data.withdrawals.length && <p className="text-sm text-white/50">So&apos;rovlar yo&apos;q</p>}
        {s.data.withdrawals.map((w) => (
          <div key={w.id} className="space-y-1.5 border-t border-white/5 pt-2.5 text-sm">
            <p><b>{uzs(w.amount)}</b> · {w.username ? `@${w.username}` : `ID ${w.telegram_id}`}</p>
            <p className="select-all font-mono text-white/70">{w.card_number}</p>
            <div className="flex gap-2">
              <button className="btn-primary flex-1 !py-2 text-xs" onClick={() => ask("To'landi deb belgilash", `${uzs(w.amount)} kartaga o'tkazilganini tasdiqlaysizmi?`, `/api/admin/market/withdrawals/${w.id}/paid/`)}>To&apos;landi</button>
              <button className="btn-ghost flex-1 !py-2 text-xs" onClick={() => ask("Rad etish", "Pul foydalanuvchi balansiga qaytadi.", `/api/admin/market/withdrawals/${w.id}/reject/`, true)}>Rad etish</button>
            </div>
          </div>
        ))}
      </section>
      <section className="glass space-y-3 p-4">
        <h2 className="font-semibold">NFT bitimlari</h2>
        {!s.data.listings.length && <p className="text-sm text-white/50">Ochiq e&apos;lonlar yo&apos;q</p>}
        {s.data.listings.map((x) => (
          <div key={x.id} className="space-y-1.5 border-t border-white/5 pt-2.5 text-sm">
            <p><button className="underline" onClick={() => openLink(`https://t.me/nft/${x.name}`)}>{x.title} #{x.number}</button> · <b>{uzs(x.buyer_total)}</b> · {STATUS_LABEL[x.status]}</p>
            <p className="text-white/60">Sotuvchi: {x.seller_username ? `@${x.seller_username}` : `ID ${x.seller_tg}`}{x.buyer_tg ? ` · Xaridor: @${x.buyer_username} (ID ${x.buyer_tg})` : ""}</p>
            <div className="flex gap-2">
              {x.status === "awaiting_transfer" ? (<>
                <button className="btn-primary flex-1 !py-2 text-xs" onClick={() => ask("NFT o'tkazilgan", "Pul sotuvchiga o'tadi. NFT xaridorda ekanini tekshirdingizmi?", `/api/admin/market/listings/${x.id}/complete/`)}>Yakunlash</button>
                <button className="btn-ghost flex-1 !py-2 text-xs" onClick={() => ask("Xaridorga qaytarish", "Pul xaridorga qaytadi. NFT o'tkazilmaganini tekshiring.", `/api/admin/market/listings/${x.id}/refund/`, true)}>Qaytarish</button>
              </>) : <button className="btn-ghost flex-1 !py-2 text-xs" onClick={() => ask("E'lonni olib tashlash", `${x.title} #${x.number} sotuvdan olinadi.`, `/api/admin/market/listings/${x.id}/cancel/`, true)}>Olib tashlash</button>}
            </div>
          </div>
        ))}
      </section>
      <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
    </div>
  );
}

export default function AdminMarket() {
  return <SuperOnly><Market /></SuperOnly>;
}

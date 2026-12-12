"use client";
import { Search } from "lucide-react";
import { useState } from "react";
import { GiftArt } from "@/components/Art";
import { OrderConfirm } from "@/components/OrderConfirm";
import { OrderDone } from "@/components/OrderDone";
import { RecipientStep, type Confirmed } from "@/components/RecipientStep";
import { Ico } from "@/components/TgEmoji";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { tap } from "@/services/telegram";
import type { Gift, GiftList, Order } from "@/types";

export default function GiftsPage() {
  const [q, setQ] = useState(""); const [cat, setCat] = useState("");
  const list = useAsync(() => api<GiftList>(`/api/gifts/?q=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}`), [q, cat]);
  const [to, setTo] = useState<Confirmed | null>(null);
  const [sel, setSel] = useState<Gift | null>(null);
  const [placed, setPlaced] = useState<Order | null>(null);
  if (placed) return <OrderDone order={placed} />;

  return (
    <div className="space-y-3.5">
      <div className="card shine enter relative flex items-center gap-4 overflow-hidden p-4" style={{ background: "radial-gradient(120% 160% at 100% 0%, rgba(96,165,250,.20) 0%, #131318 55%)" }}>
        <Ico slot="gift" size={58} fallback={<GiftArt size={58} className="float" />} />
        <div className="relative z-[2]"><h1 className="font-display text-[20px] font-bold leading-tight">Telegram Gift</h1><p className="mt-0.5 text-[13px] text-white/55">Yaqinlaringizni xursand qiling</p></div>
      </div>

      <div className="enter enter-1"><RecipientStep onConfirm={setTo} onReset={() => { setTo(null); setSel(null); }} /></div>

      <div className="enter enter-2 relative"><Search className="absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-white/35" /><input className="input !pl-10" placeholder="Gift qidirish" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <p className="px-1 text-[12.5px] text-white/45">Gift darhol borishi uchun qabul qiluvchi botga /start bosgan bo&apos;lsin. Aks holda admin qo&apos;lda yuboradi.</p>
      {list.data && list.data.categories.length > 1 && (
        <div className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4">
          {["", ...list.data.categories].map((c) => (
            <button key={c || "all"} onClick={() => { tap(); setCat(c); }}
              className={`press shrink-0 rounded-full border px-3.5 py-1.5 text-[13px] font-medium transition-colors ${cat === c ? "border-gold-400/70 bg-gold-400/10 text-gold-200" : "border-white/[.07] bg-ink-800 text-white/65"}`}>{c || "Hammasi"}</button>))}
        </div>
      )}

      {list.loading ? <div className="grid grid-cols-2 gap-3"><Skeleton className="h-48" /><Skeleton className="h-48" /></div> : list.error ? <ErrorState text="Katalogni yuklab bo'lmadi" onRetry={list.reload} /> :
        !list.data!.gifts.length ? <EmptyState title="Giftlar hozircha yo'q" hint="Tez orada katalogga yangi giftlar qo'shiladi." /> : (
          <div className="grid grid-cols-2 gap-3">
            {list.data!.gifts.map((g) => {
              const on = sel?.id === g.id;
              return (
                <button key={g.id} disabled={!g.is_available} onClick={() => { tap(); setSel(g); }}
                  className={`press flex flex-col gap-2 rounded-[22px] border p-2.5 text-left transition-colors disabled:opacity-40 ${on ? "border-gold-400/80 bg-gold-400/[.06]" : "border-white/[.06] bg-ink-800"}`}>
                  <div className="flex aspect-square items-center justify-center overflow-hidden rounded-2xl bg-ink-900">
                    {g.image_url ? /* eslint-disable-next-line @next/next/no-img-element */ <img src={g.image_url} alt={g.name} loading="lazy" decoding="async" className="h-full w-full object-cover" /> : <GiftArt size={56} />}
                  </div>
                  <div className="px-1 pb-1"><p className="truncate text-[14px] font-semibold">{g.name}</p>
                    <p className={`text-[12.5px] font-semibold ${on ? "text-gold-300" : "text-white/60"}`}>{g.is_available ? uzs(g.price) : "Mavjud emas"}</p></div>
                </button>
              );
            })}
          </div>
        )}
      {sel && !to && <p className="text-center text-[13px] text-amber-300">Avval qabul qiluvchining username&apos;ini kiriting</p>}
      {to && sel && <OrderConfirm title={sel.name} total={sel.price} path="/api/gifts/orders/" extra={{ gift_id: sel.id }} to={to} onDone={setPlaced} />}
    </div>
  );
}

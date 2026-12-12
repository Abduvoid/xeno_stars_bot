"use client";
import { useState } from "react";
import { StarArt } from "@/components/Art";
import { OrderConfirm } from "@/components/OrderConfirm";
import { OrderDone } from "@/components/OrderDone";
import { RecipientStep, type Confirmed } from "@/components/RecipientStep";
import { Ico } from "@/components/TgEmoji";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { parseAmount, uzs } from "@/services/format";
import { tap } from "@/services/telegram";
import type { Order, StarsPackages } from "@/types";

const fmt = (n: number) => n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");

export default function StarsPage() {
  const s = useAsync(() => api<StarsPackages>("/api/stars/packages/"));
  const [to, setTo] = useState<Confirmed | null>(null);
  const [qty, setQty] = useState<number | null>(null);
  const [custom, setCustom] = useState("");
  const [placed, setPlaced] = useState<Order | null>(null);
  const d = s.data;

  if (placed) return <OrderDone order={placed} />;
  const customN = parseAmount(custom);
  const customOk = !!d && customN !== null && customN >= d.min_qty && customN <= d.max_qty;

  return (
    <div className="space-y-3.5">
      {/* header card */}
      <div className="card shine enter relative flex items-center gap-4 overflow-hidden p-4"
        style={{ background: "radial-gradient(120% 160% at 100% 0%, rgba(245,196,81,.16) 0%, #101B30 55%)" }}>
        <Ico slot="star" size={58} fallback={<StarArt size={58} className="float" />} />
        <div className="relative z-[2]">
          <h1 className="font-display text-[20px] font-bold leading-tight">Telegram Stars</h1>
          {s.loading ? <span className="mt-1.5 inline-block h-4 w-32 rounded skeleton" /> :
            <p className="mt-0.5 text-[13px] text-white/55">1 Star = <b className="gold-text text-[15px]">{d?.unit_price ? uzs(d.unit_price) : "—"}</b></p>}
        </div>
      </div>

      {s.error ? <ErrorState text="Narxni yuklab bo'lmadi" onRetry={s.reload} /> : (<>
        <div className="enter enter-1"><RecipientStep onConfirm={setTo} onReset={() => { setTo(null); setQty(null); }} /></div>

        {s.loading ? <Skeleton className="h-40" /> : d && d.unit_price && (
          <div className={`enter enter-2 space-y-3 transition-opacity duration-200 ${to ? "" : "pointer-events-none opacity-40"}`}>
            <p className="label px-1">{to ? "Miqdorni tanlang" : "Avval qabul qiluvchini kiriting"}</p>
            <div className="grid grid-cols-3 gap-2.5">
              {d.packages.map((p) => {
                const on = qty === p.quantity && !custom;
                return (
                  <button key={p.id} onClick={() => { tap(); setQty(p.quantity); setCustom(""); }}
                    className={`press relative rounded-2xl border p-3 text-center transition-colors ${on ? "border-gold-400/80 bg-gold-400/[.08]" : "border-white/[.06] bg-ink-800"}`}>
                    <div className="flex items-center justify-center gap-1"><StarArt size={16} /><span className="font-display text-[16px] font-bold">{fmt(p.quantity)}</span></div>
                    <p className={`mt-1 text-[11.5px] ${on ? "text-gold-300" : "text-white/50"}`}>{uzs(p.price)}</p>
                  </button>
                );
              })}
            </div>
            <div className={`rounded-2xl border bg-ink-800 p-3 transition-colors ${custom && customOk ? "border-gold-400/80" : "border-white/[.06]"}`}>
              <div className="flex items-center gap-2">
                <StarArt size={20} />
                <input className="w-full bg-transparent text-[15px] font-semibold outline-none placeholder:font-normal placeholder:text-white/30" inputMode="numeric"
                  placeholder={`Boshqa miqdor (${d.min_qty}–${fmt(d.max_qty)})`} value={custom}
                  onChange={(e) => { const v = e.target.value.replace(/[^\d]/g, ""); setCustom(v); const n = parseAmount(v); setQty(n !== null && n >= d.min_qty && n <= d.max_qty ? n : null); }} />
                {custom && <span className={`shrink-0 text-[12px] ${customOk ? "text-gold-300" : "text-rose-300"}`}>{customOk && customN ? uzs(customN * d.unit_price) : `${d.min_qty}–${fmt(d.max_qty)}`}</span>}
              </div>
            </div>
          </div>
        )}
        {d && !s.loading && !d.unit_price && <ErrorState text="Narx hali belgilanmagan. Admin bilan bog'laning." />}

        {to && d?.unit_price && qty && (custom === "" || customOk) &&
          <OrderConfirm title={`${fmt(qty)} Stars`} total={qty * d.unit_price} path="/api/stars/orders/" extra={{ quantity: qty }} to={to} onDone={setPlaced} />}
      </>)}
    </div>
  );
}

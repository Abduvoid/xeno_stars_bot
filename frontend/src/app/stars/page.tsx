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
  const [to, setTo]       = useState<Confirmed | null>(null);
  const [qty, setQty]     = useState<number | null>(null);
  const [custom, setCustom] = useState("");
  const [placed, setPlaced] = useState<Order | null>(null);
  const d = s.data;

  if (placed) return <OrderDone order={placed} />;
  const customN  = parseAmount(custom);
  const customOk = !!d && customN !== null && customN >= d.min_qty && customN <= d.max_qty;

  return (
    <div className="space-y-3.5">

      {/* ── header ── */}
      <div
        className="card shine enter relative flex items-center gap-4 overflow-hidden p-4"
        style={{
          background:
            "radial-gradient(130% 180% at 100% 0%, rgba(245,196,81,.20) 0%, transparent 50%)," +
            "linear-gradient(145deg, rgba(18,32,58,.90) 0%, rgba(8,15,30,.95) 100%)",
        }}
      >
        {/* subtle glow behind art */}
        <div className="pointer-events-none absolute -left-4 top-1/2 h-28 w-28 -translate-y-1/2 rounded-full"
          style={{ background: "radial-gradient(circle, rgba(245,196,81,.20) 0%, transparent 70%)" }} />
        <Ico slot="star" size={60} fallback={<StarArt size={60} className="float" />} />
        <div className="relative z-[2]">
          <h1 className="font-display text-[22px] font-extrabold leading-tight">Telegram Stars</h1>
          {s.loading
            ? <span className="mt-1.5 inline-block h-4 w-32 rounded skeleton" />
            : <p className="mt-0.5 text-[13px] text-white/55">
                1 Star = <b className="gold-text text-[16px]">{d?.unit_price ? uzs(d.unit_price) : "—"}</b>
              </p>}
        </div>
      </div>

      {s.error ? <ErrorState text="Narxni yuklab bo'lmadi" onRetry={s.reload} /> : (<>

        {/* ── recipient ── */}
        <div className="enter enter-1">
          <RecipientStep onConfirm={setTo} onReset={() => { setTo(null); setQty(null); }} />
        </div>

        {s.loading ? <Skeleton className="h-44" /> : d && d.unit_price && (
          <div className={`enter enter-2 space-y-3 transition-opacity duration-200 ${to ? "" : "pointer-events-none opacity-40"}`}>
            <p className="label px-1">
              {to ? "Miqdorni tanlang" : "Avval qabul qiluvchini kiriting"}
            </p>

            {/* ── packages grid ── */}
            <div className="grid grid-cols-3 gap-2.5">
              {d.packages.map((p) => {
                const on = qty === p.quantity && !custom;
                return (
                  <button key={p.id} onClick={() => { tap(); setQty(p.quantity); setCustom(""); }}
                    className="press relative flex flex-col items-center rounded-2xl border p-3.5 text-center transition-all"
                    style={on ? {
                      border: "1px solid rgba(245,196,81,.85)",
                      background: "rgba(245,196,81,.08)",
                      boxShadow: "0 0 24px -8px rgba(245,196,81,.55), inset 0 1px 0 rgba(245,196,81,.14)",
                    } : {
                      border: "1px solid rgba(255,255,255,.07)",
                      background: "rgba(16,27,48,1)",
                    }}>
                    {/* subtle star glow when selected */}
                    {on && (
                      <div className="pointer-events-none absolute inset-0 rounded-2xl"
                        style={{ background: "radial-gradient(circle at 50% 30%, rgba(245,196,81,.12) 0%, transparent 65%)" }} />
                    )}
                    <div className="relative z-[1] flex items-center justify-center gap-1 mb-1">
                      <StarArt size={17} />
                      <span className={`font-display text-[18px] font-extrabold ${on ? "text-gold-200" : "text-white"}`}>
                        {fmt(p.quantity)}
                      </span>
                    </div>
                    <p className={`relative z-[1] text-[12px] font-semibold ${on ? "text-gold-300" : "text-white/50"}`}>
                      {uzs(p.price)}
                    </p>
                  </button>
                );
              })}
            </div>

            {/* ── custom amount ── */}
            <div
              className="rounded-2xl border p-3 transition-all"
              style={custom && customOk ? {
                border: "1px solid rgba(245,196,81,.80)",
                background: "rgba(245,196,81,.05)",
                boxShadow: "0 0 18px -10px rgba(245,196,81,.4)",
              } : {
                border: "1px solid rgba(255,255,255,.07)",
                background: "rgba(16,27,48,1)",
              }}>
              <div className="flex items-center gap-2">
                <StarArt size={20} />
                <input
                  className="w-full bg-transparent text-[15px] font-semibold outline-none placeholder:font-normal placeholder:text-white/30"
                  inputMode="numeric"
                  placeholder={`Boshqa miqdor (${d.min_qty}–${fmt(d.max_qty)})`}
                  value={custom}
                  onChange={(e) => {
                    const v = e.target.value.replace(/[^\d]/g, "");
                    setCustom(v);
                    const n = parseAmount(v);
                    setQty(n !== null && n >= d.min_qty && n <= d.max_qty ? n : null);
                  }}
                />
                {custom && (
                  <span className={`shrink-0 text-[12px] font-semibold ${customOk ? "text-gold-300" : "text-rose-300"}`}>
                    {customOk && customN ? uzs(customN * d.unit_price) : `${d.min_qty}–${fmt(d.max_qty)}`}
                  </span>
                )}
              </div>
            </div>
          </div>
        )}

        {d && !s.loading && !d.unit_price && (
          <ErrorState text="Narx hali belgilanmagan. Admin bilan bog'laning." />
        )}

        {to && d?.unit_price && qty && (custom === "" || customOk) && (
          <OrderConfirm title={`${fmt(qty)} Stars`} total={qty * d.unit_price}
            path="/api/stars/orders/" extra={{ quantity: qty }} to={to} onDone={setPlaced} />
        )}
      </>)}
    </div>
  );
}

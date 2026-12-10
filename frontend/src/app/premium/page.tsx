"use client";
import { Check, Headset } from "lucide-react";
import { useState } from "react";
import { PremiumArt } from "@/components/Art";
import { OrderConfirm } from "@/components/OrderConfirm";
import { OrderDone } from "@/components/OrderDone";
import { RecipientStep, type Confirmed } from "@/components/RecipientStep";
import { Ico } from "@/components/TgEmoji";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { openSupport, tap } from "@/services/telegram";
import type { Order, PremiumPlans } from "@/types";

const LABEL: Record<number, string> = { 1: "1 oy", 3: "3 oy", 6: "6 oy", 12: "12 oy" };
const PERKS = ["Reklamasiz Telegram", "4 GB gacha fayllar", "Premium emoji va stikerlar", "Tezroq yuklab olish"];

export default function PremiumPage() {
  const plans = useAsync(() => api<PremiumPlans>("/api/premium/"));
  const [to, setTo] = useState<Confirmed | null>(null);
  const [months, setMonths] = useState<number | null>(null);
  const [placed, setPlaced] = useState<Order | null>(null);
  if (placed) return <OrderDone order={placed} />;

  const list = plans.data?.plans.filter((p) => p.price) ?? [];
  const plan = list.find((p) => p.months === months);
  // cheapest per-month plan is highlighted (computed from real prices, never assumed)
  const best = list.length > 1 ? list.reduce((a, b) => (a.price! / a.months <= b.price! / b.months ? a : b)) : null;

  return (
    <div className="space-y-3.5">
      <div className="card shine enter relative overflow-hidden p-4" style={{ background: "radial-gradient(120% 160% at 100% 0%, rgba(139,92,246,.30) 0%, #131318 58%)" }}>
        <div className="relative z-[2] flex items-center gap-4">
          <Ico slot="premium" size={58} fallback={<PremiumArt size={58} className="float" />} />
          <div><h1 className="font-display text-[20px] font-bold leading-tight">Telegram <span className="violet-text">Premium</span></h1>
            <p className="mt-0.5 text-[13px] text-white/55">Do&apos;stingizga yoki o&apos;zingizga sovg&apos;a qiling</p></div>
        </div>
        <div className="relative z-[2] mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5">
          {PERKS.map((t) => <p key={t} className="flex items-center gap-1.5 text-[12px] text-white/70"><Check className="h-3.5 w-3.5 shrink-0 text-electric-400" strokeWidth={3} />{t}</p>)}
        </div>
      </div>

      <div className="enter enter-1"><RecipientStep onConfirm={setTo} onReset={() => { setTo(null); setMonths(null); }} /></div>

      {plans.loading ? <Skeleton className="h-48" /> : plans.error ? <ErrorState text="Narxlarni yuklab bo'lmadi" onRetry={plans.reload} /> : (
        <div className={`enter enter-2 space-y-2.5 transition-opacity duration-200 ${to ? "" : "pointer-events-none opacity-40"}`}>
          <p className="label px-1">{to ? "Muddatni tanlang" : "Avval qabul qiluvchini kiriting"}</p>
          {!list.length && <ErrorState text="Narxlar hali belgilanmagan" />}
          {list.map((p) => {
            const on = months === p.months;
            return (
              <button key={p.months} onClick={() => { tap(); setMonths(p.months); }}
                className={`press relative flex w-full items-center gap-3 rounded-2xl border p-3.5 text-left transition-colors ${on ? "border-electric-400/80 bg-electric-500/[.10]" : "border-white/[.06] bg-ink-800"}`}>
                <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${on ? "border-electric-400 bg-electric-500" : "border-white/20"}`}>{on && <Check className="h-3 w-3" strokeWidth={4} />}</span>
                <div className="flex-1">
                  <p className="flex items-center gap-2 font-display text-[15px] font-bold">{LABEL[p.months] ?? `${p.months} oy`}
                    {best?.months === p.months && <span className="rounded-full bg-gold-400/15 px-2 py-0.5 font-sans text-[10px] font-bold text-gold-300">ENG FOYDALI</span>}</p>
                  <p className="text-[11.5px] text-white/45">oyiga {uzs(Math.round(p.price! / p.months))}</p>
                </div>
                <p className={`font-display text-[15px] font-bold ${on ? "text-white" : "text-white/85"}`}>{uzs(p.price!)}</p>
              </button>
            );
          })}
        </div>
      )}

      {to && plan?.price && months && <OrderConfirm title={`Premium ${LABEL[months] ?? `${months} oy`}`} total={plan.price} path="/api/premium/orders/" extra={{ months }} to={to} onDone={setPlaced} />}
      {plans.data && <button className="btn-ghost w-full !py-2.5 text-[13px] text-white/70" onClick={() => openSupport(plans.data!.admin_username)}><Headset className="h-4 w-4" />Savol bormi? Admin bilan bog&apos;laning</button>}
    </div>
  );
}

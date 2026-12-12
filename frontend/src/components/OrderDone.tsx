"use client";
import { Check, Clock3, RotateCcw, Wrench } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/services/api";
import { uzs } from "@/services/format";
import { haptic, openSupport } from "@/services/telegram";
import type { Order, PublicSettings } from "@/types";

export const orderTitle = (o: Order) => (o.kind === "stars" ? `${o.quantity} Stars` : o.kind === "premium" ? `Premium ${o.months} oy` : o.gift_name || "Gift");

/** Shown after a purchase. Polls the order and turns green only when the backend reports verified delivery. */
export function OrderDone({ order }: { order: Order }) {
  const [o, setO] = useState(order);
  useEffect(() => {
    if (o.status !== "processing") return;
    let live = true, n = 0;
    const t = setInterval(async () => {
      if (++n > 60) return clearInterval(t);
      try {
        const fresh = await api<Order>(`/api/orders/${o.id}/`);
        if (live && fresh.status !== o.status) {
          setO(fresh);
          if (fresh.status === "completed") haptic("success");
        }
      } catch { /* keep polling */ }
    }, 3000);
    return () => { live = false; clearInterval(t); };
  }, [o.id, o.status]);

  // 1-month Premium is connected by the admin: offer the chat with a ready-made message.
  const contact = o.kind === "premium" && o.months === 1 && (o.status === "processing" || o.status === "manual_processing");
  const [admin, setAdmin] = useState("");
  useEffect(() => {
    if (contact) api<PublicSettings>("/api/public/settings/", { auth: false }).then((s) => setAdmin(s.admin_username)).catch(() => {});
  }, [contact]);

  const done = o.status === "completed", failed = o.status === "failed", manual = o.status === "manual_processing";
  const tone = done ? "#34D399" : failed ? "#FB7185" : manual ? "#FBBF24" : "#F5C451";
  return (
    <div className="space-y-4 pt-6 text-center">
      <div className="relative mx-auto flex h-28 w-28 items-center justify-center">
        <div className="absolute inset-0 rounded-full" style={{ background: `radial-gradient(circle, ${tone}33 0%, transparent 70%)` }} />
        {o.status === "processing" && <div className="spin-slow absolute inset-3 rounded-full border-[3px] border-white/[.06]" style={{ borderTopColor: tone }} />}
        <div key={o.status} className="pop flex h-16 w-16 items-center justify-center rounded-full" style={{ background: `${tone}22`, color: tone }}>
          {done ? <Check className="h-9 w-9" strokeWidth={3} /> : failed ? <RotateCcw className="h-8 w-8" /> : manual ? <Wrench className="h-8 w-8" /> : <Clock3 className="h-8 w-8" />}
        </div>
      </div>
      <div>
        <h1 className="font-display text-[22px] font-bold">{done ? "Muvaffaqiyatli!" : failed ? "Bajarilmadi" : manual ? "Tez orada yetkaziladi" : "Yetkazilmoqda…"}</h1>
        <p className="mt-1 text-[13px] text-white/50">
          {done ? "Buyurtma qabul qiluvchiga yetkazildi" : failed ? (o.failure_reason === "TON yetarli emas" ? "TON yetarli emas, admin bilan bog'laning. Pul hisobingizga qaytarildi" : "Pul hisobingizga qaytarildi") : manual ? "Buyurtmangiz navbatda, biz kuzatib turibmiz" : "Odatda 10–20 soniya davom etadi"}
        </p>
      </div>
      <div className="card space-y-2.5 p-4 text-left text-sm">
        <Row k="Buyurtma" v={orderTitle(o)} />
        <Row k="Qabul qiluvchi" v={`@${o.recipient_username}`} />
        <Row k="To'landi" v={uzs(o.total_price)} strong />
      </div>
      {contact && admin && (
        <button className="btn-primary w-full" onClick={() => openSupport(admin, `Assalomu alaykum! Men ${o.months} oylik Telegram Premium sotib oldim.\nBuyurtma: #${o.id.slice(0, 8)}\nPremium ulanadigan akkaunt: @${o.recipient_username}\nTo'langan: ${uzs(o.total_price)}`)}>
          Admin bilan bog&apos;lanish
        </button>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Link href="/orders" className="btn-ghost">Buyurtmalarim</Link>
        <Link href="/" className="btn-primary">Asosiy</Link>
      </div>
    </div>
  );
}
const Row = ({ k, v, strong }: { k: string; v: string; strong?: boolean }) => (
  <div className="flex items-center justify-between gap-3"><span className="text-white/50">{k}</span><span className={`truncate ${strong ? "font-display font-bold text-gold-300" : "font-medium"}`}>{v}</span></div>
);

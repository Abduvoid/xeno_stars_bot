"use client";
import { ArrowLeft, Ban, Coins, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ActionDialog, adminErr, orderTitle, who, type DialogSpec } from "@/components/admin";
import { ErrorState, Skeleton, StatusBadge } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/hooks/useToast";
import { api, ApiError } from "@/services/api";
import { dateTime, uzs } from "@/services/format";
import type { AdminUser, AdminUserDetail } from "@/types";

const TX: Record<string, string> = { deposit: "Depozit", purchase: "Xarid", refund: "Qaytarish", adjustment: "Tuzatish", sale: "NFT sotuvi", withdrawal: "Pul yechish" };

/** Signed integer UZS: "-15 000" or "25000". Anything else (decimals, letters) is rejected. */
function parseSigned(raw: string): number | null {
  const s = raw.replace(/\s/g, "");
  return /^-?\d{1,12}$/.test(s) && Number(s) !== 0 ? Number(s) : null;
}

export default function AdminUserPage() {
  const { id } = useParams<{ id: string }>();
  const { profile } = useAuth();
  const toast = useToast();
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const u = useAsync(() => api<AdminUserDetail>(`/api/admin/users/${id}/`), [id]);
  const d = u.data;
  const canEdit = !!profile?.is_superuser && !!d && !d.is_superuser && d.telegram_id !== profile.telegram_id;

  const block = () => d && setDialog({
    title: d.is_blocked ? "Blokdan chiqarish" : "Bloklash", danger: !d.is_blocked, confirm: d.is_blocked ? "Chiqarish" : "Bloklash",
    text: d.is_blocked ? "Foydalanuvchi yana bot va ilovadan foydalana oladi." : "Foydalanuvchi bot va ilovaga kira olmaydi. Balansi saqlanib qoladi.",
    fields: d.is_blocked ? [] : [{ name: "reason", label: "Sabab (faqat audit uchun)" }],
    run: async (v) => { await api<AdminUser>(`/api/admin/users/${id}/block/`, { method: "POST", body: { blocked: !d.is_blocked, reason: v.reason ?? "" } }); toast("ok", "Saqlandi"); u.reload(); },
  });
  const staff = () => d && setDialog({
    title: d.is_staff ? "Admin huquqini olish" : "Admin (moderator) qilish", confirm: "Tasdiqlash", danger: d.is_staff,
    text: d.is_staff ? "Endi depozit va buyurtmalarni boshqara olmaydi." : "Depozitlarni tasdiqlash, buyurtmalarni yakunlash va statistikani ko'rish huquqini oladi. Narx, karta va supplierlarni faqat siz o'zgartirasiz.",
    run: async () => { await api<AdminUser>(`/api/admin/users/${id}/staff/`, { method: "POST", body: { is_staff: !d.is_staff } }); toast("ok", "Saqlandi"); u.reload(); },
  });
  const adjust = () => {
    const key = crypto.randomUUID().replace(/-/g, ""); // one key per dialog: a double tap cannot apply twice
    setDialog({
      title: "Balansni tuzatish", confirm: "Saqlash",
      text: "Musbat summa qo'shadi, manfiy summa ayiradi (masalan -15000). Ledgerga «tuzatish» sifatida yoziladi va o'chirib bo'lmaydi.",
      fields: [{ name: "amount", label: "Summa (so'm)", type: "number", placeholder: "25000 yoki -15000", required: true },
               { name: "reason", label: "Sabab", placeholder: "Masalan: kompensatsiya", required: true }],
      run: async (v) => {
        const amount = parseSigned(v.amount);
        if (amount === null) throw new ApiError("bad_amount", "Summa butun son bo'lishi kerak, masalan 25000 yoki -15000.", 400);
        await api(`/api/admin/users/${id}/adjust/`, { method: "POST", body: { amount, reason: v.reason.trim(), idempotency_key: key } });
        toast("ok", "Balans yangilandi"); u.reload();
      },
    });
  };

  if (u.loading && !d) return <Skeleton className="h-64" />;
  if (u.error || !d) return <ErrorState text={adminErr(u.error)} onRetry={u.reload} />;
  const rows: [string, string][] = [
    ["Telegram ID", String(d.telegram_id ?? "—")], ["Username", d.tg_username ? `@${d.tg_username}` : "—"],
    ["Ro'yxatdan o'tgan", dateTime(d.date_joined)], ["Buyurtmalar", String(d.orders_count)], ["Sarflagan", uzs(d.spent)],
  ];
  return (
    <div className="space-y-4">
      <Link href="/admin/users" className="inline-flex items-center gap-1 text-sm text-white/60"><ArrowLeft className="h-4 w-4" />Orqaga</Link>
      <div className="glass space-y-3 p-5">
        <div className="flex items-start justify-between">
          <div><p className="font-display text-xl font-bold">{d.first_name || who(d)}</p>
            <p className="text-xs text-white/50">{d.is_superuser ? "Bosh admin" : d.is_staff ? "Admin" : "Mijoz"}{d.is_blocked ? " · bloklangan" : ""}</p></div>
          <p className="gold-text text-2xl">{uzs(d.balance)}</p>
        </div>
        <div className="flex justify-between text-sm"><span className="text-white/60">Telefon</span>
          {d.phone ? <a href={`tel:${d.phone}`} className="font-medium text-gold-300">{d.phone}</a> : <span className="text-white/40">—</span>}</div>
        {rows.map(([k, v]) => <div key={k} className="flex justify-between text-sm"><span className="text-white/60">{k}</span><span>{v}</span></div>)}
      </div>
      {canEdit && (
        <div className="grid grid-cols-3 gap-2">
          <button className="btn-ghost flex-col !gap-1 !py-3 text-xs" onClick={adjust}><Coins className="h-5 w-5 text-gold-400" />Balans</button>
          <button className="btn-ghost flex-col !gap-1 !py-3 text-xs" onClick={staff}><ShieldCheck className="h-5 w-5 text-electric-400" />{d.is_staff ? "Admin emas" : "Admin qilish"}</button>
          <button className="btn-ghost flex-col !gap-1 !py-3 text-xs" onClick={block}><Ban className="h-5 w-5 text-rose-400" />{d.is_blocked ? "Blokdan chiqarish" : "Bloklash"}</button>
        </div>
      )}

      <section className="space-y-2"><h2 className="font-semibold">Hamyon tarixi</h2>
        {!d.transactions.length ? <p className="text-sm text-white/50">Tranzaksiyalar yo&apos;q</p> :
          <div className="glass divide-y divide-white/5">{d.transactions.map((t) => (
            <div key={t.id} className="flex justify-between gap-3 px-4 py-2.5 text-sm">
              <div className="min-w-0"><p>{TX[t.tx_type] ?? t.tx_type}</p><p className="truncate text-xs text-white/45">{t.description || t.reference} · {dateTime(t.created_at)}</p></div>
              <div className="text-right"><p className={t.amount > 0 ? "text-emerald-300" : "text-rose-300"}>{t.amount > 0 ? "+" : ""}{uzs(t.amount)}</p><p className="text-xs text-white/40">{uzs(t.balance_after)}</p></div>
            </div>))}</div>}
      </section>

      <section className="space-y-2"><div className="flex items-baseline justify-between"><h2 className="font-semibold">Buyurtmalar</h2></div>
        {!d.orders.length ? <p className="text-sm text-white/50">Buyurtmalar yo&apos;q</p> :
          <div className="glass divide-y divide-white/5">{d.orders.map((o) => (
            <div key={o.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
              <div className="min-w-0"><p className="truncate">{orderTitle(o)} → @{o.recipient_username}</p><p className="text-xs text-white/45">{uzs(o.total_price)} · {dateTime(o.created_at)}</p></div>
              <StatusBadge status={o.status} /></div>))}</div>}
      </section>

      <section className="space-y-2"><h2 className="font-semibold">Depozitlar</h2>
        {!d.deposits.length ? <p className="text-sm text-white/50">Depozitlar yo&apos;q</p> :
          <div className="glass divide-y divide-white/5">{d.deposits.map((x) => (
            <div key={x.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
              <div><p>{uzs(x.amount)}</p><p className="text-xs text-white/45">{x.card_name} · {dateTime(x.created_at)}</p></div>
              <StatusBadge status={x.status} /></div>))}</div>}
      </section>
      <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
    </div>
  );
}

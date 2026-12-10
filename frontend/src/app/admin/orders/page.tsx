"use client";
import { CheckCircle2, RotateCcw, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ActionDialog, adminErr, Chips, MoreButton, orderTitle, SearchBox, usePaged, who, type DialogSpec } from "@/components/admin";
import { EmptyState, ErrorState, Skeleton, StatusBadge } from "@/components/ui";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { dateTime, uzs } from "@/services/format";
import type { AdminOrder } from "@/types";

type St = "manual_processing" | "processing" | "completed" | "failed" | "";
type Kind = "" | "stars" | "gift" | "premium";
const STATUSES: [St, string][] = [["manual_processing", "Qo'lda"], ["processing", "Jarayonda"], ["completed", "Bajarilgan"], ["failed", "Qaytarilgan"], ["", "Hammasi"]];
const KINDS: [Kind, string][] = [["", "Barchasi"], ["stars", "Stars"], ["gift", "Gift"], ["premium", "Premium"]];

export default function AdminOrders() {
  const toast = useToast();
  const [status, setStatus] = useState<St>("manual_processing");
  const [kind, setKind] = useState<Kind>("");
  const [q, setQ] = useState("");
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const list = usePaged<AdminOrder>(`/api/admin/orders/?status=${status}&kind=${kind}&q=${encodeURIComponent(q)}`);
  const done = (r: AdminOrder, text: string) => { list.replace((x) => x.id === r.id, r); toast("ok", text); };

  const complete = (o: AdminOrder) => setDialog({
    title: "Bajarildi deb belgilash", confirm: "Tasdiqlash",
    text: `Faqat ${orderTitle(o)} @${o.recipient_username} ga haqiqatan yetkazilganidan keyin tasdiqlang. Mijozga xabar boradi.`,
    fields: [{ name: "reference", label: "Yetkazish havolasi yoki tranzaksiya ID", placeholder: "Fragment tx, skrinshot ID…", required: true }],
    run: async (v) => done(await api<AdminOrder>(`/api/admin/orders/${o.id}/complete/`, { method: "POST", body: { reference: v.reference.trim() } }), "Bajarildi"),
  });
  const fail = (o: AdminOrder) => setDialog({
    title: "Bekor qilish va pulni qaytarish", confirm: "Qaytarish", danger: true,
    text: `${uzs(o.total_price)} mijoz balansiga bir marta qaytariladi.`,
    fields: [{ name: "reason", label: "Sabab (mijozga yuboriladi)", placeholder: "Masalan: username topilmadi" }],
    run: async (v) => done(await api<AdminOrder>(`/api/admin/orders/${o.id}/fail/`, { method: "POST", body: { reason: (v.reason ?? "").trim() } }), "Pul qaytarildi"),
  });
  const requeue = (o: AdminOrder) => setDialog({
    title: "Supplierga qayta yuborish", confirm: "Yuborish",
    text: "Buyurtma qayta avtomatik ishlov navbatiga qo'yiladi. Supplier ulanmagan bo'lsa, yana qo'lda bajarish navbatiga qaytadi.",
    run: async () => done(await api<AdminOrder>(`/api/admin/orders/${o.id}/requeue/`, { method: "POST" }), "Navbatga qo'yildi"),
  });

  return (
    <div className="space-y-3">
      <Chips value={status} options={STATUSES} onChange={setStatus} />
      <Chips value={kind} options={KINDS} onChange={setKind} />
      <SearchBox onSearch={setQ} placeholder="@username, Telegram ID yoki buyurtma ID" />
      {list.error ? <ErrorState text={adminErr(list.error)} onRetry={list.reload} />
        : list.loading && !list.items.length ? <Skeleton className="h-32" />
        : !list.items.length ? <EmptyState title="Buyurtmalar yo'q" />
        : list.items.map((o) => (
          <div key={o.id} className="glass space-y-2 p-4">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-semibold">{orderTitle(o)} → @{o.recipient_username}{!o.recipient_verified && <span className="ml-1 text-xs text-amber-300">(tekshirilmagan)</span>}</p>
                <p className="text-sm">{uzs(o.total_price)} · <Link href={`/admin/users/${o.user_id}`} className="text-electric-400">{who(o)}</Link></p>
                <p className="text-xs text-white/50">{dateTime(o.created_at)} · {o.supplier_name ?? "supplier yo'q"}{o.attempts ? ` · ${o.attempts} urinish` : ""}</p>
                {o.external_id && <p className="truncate text-xs text-white/50">Ref: {o.external_id}</p>}
                {o.last_error && <p className="text-xs text-rose-300">Xato: {o.last_error}</p>}
                {o.failure_reason && <p className="text-xs text-rose-300">Sabab: {o.failure_reason}</p>}
                <p className="truncate font-mono text-[10px] text-white/30">{o.id}</p>
              </div>
              <StatusBadge status={o.status} />
            </div>
            {o.status === "manual_processing" && (
              <div className="flex flex-wrap gap-2">
                <button className="btn-primary !px-3 !py-2 text-sm" onClick={() => complete(o)}><CheckCircle2 className="h-4 w-4" />Bajarildi</button>
                <button className="btn-ghost !px-3 !py-2 text-sm" onClick={() => requeue(o)}><RotateCcw className="h-4 w-4" />Qayta</button>
                <button className="btn-ghost !px-3 !py-2 text-sm text-rose-300" onClick={() => fail(o)}><XCircle className="h-4 w-4" />Qaytarish</button>
              </div>
            )}
          </div>
        ))}
      <MoreButton shown={list.items.length} count={list.count} loading={list.loading} onMore={list.more} />
      <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
    </div>
  );
}

"use client";
import { AlertTriangle, Plus, Wallet } from "lucide-react";
import { useState } from "react";
import { ActionDialog, adminErr, SuperOnly, type DialogSpec } from "@/components/admin";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api, ApiError } from "@/services/api";
import { parseAmount } from "@/services/format";
import type { Supplier } from "@/types";

type List = { kinds: string[]; results: Supplier[] };
type Balance = { supported: boolean; balance: number | null; error: string };
const TX: Record<string, string> = { pending: "kutilmoqda", delivered: "yetkazildi", failed: "xato", manual: "qo'lda" };

export default function AdminSuppliers() {
  const toast = useToast();
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const [balances, setBalances] = useState<Record<number, string>>({});
  const s = useAsync(() => api<List>("/api/admin/suppliers/"));
  const realKinds = s.data?.kinds.filter((k) => k !== "manual") ?? [];

  const add = () => setDialog({
    title: "Supplier qo'shish", confirm: "Qo'shish",
    text: `Faqat kodda haqiqiy adapteri bor turni tanlash mumkin. Mavjud turlar: ${s.data?.kinds.join(", ")}.`,
    fields: [{ name: "name", label: "Nomi", required: true }, { name: "slug", label: "Slug (lotin, masalan: main)", required: true },
             { name: "kind", label: "Turi", placeholder: s.data?.kinds[0], required: true }, { name: "priority", label: "Ustuvorlik (kichigi birinchi)", type: "number", placeholder: "100" }],
    run: async (v) => {
      const priority = v.priority?.trim() ? parseAmount(v.priority) : 100;
      if (priority === null) throw new ApiError("bad_number", "Ustuvorlik butun son bo'lishi kerak.", 400);
      await api("/api/admin/suppliers/", { method: "POST", body: { name: v.name.trim(), slug: v.slug.trim(), kind: v.kind.trim(), priority } });
      s.reload();
    },
  });
  const toggle = async (x: Supplier) => {
    try { await api(`/api/admin/suppliers/${x.id}/`, { method: "PATCH", body: { is_active: !x.is_active } }); s.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const balance = async (x: Supplier) => {
    setBalances((b) => ({ ...b, [x.id]: "…" }));
    try {
      const r = await api<Balance>(`/api/admin/suppliers/${x.id}/balance/`);
      setBalances((b) => ({ ...b, [x.id]: !r.supported ? "Balans API yo'q" : r.error ? `Xato: ${r.error}` : String(r.balance) }));
    } catch (e) { setBalances((b) => ({ ...b, [x.id]: adminErr(e) })); }
  };

  return (
    <SuperOnly>
      <div className="space-y-3">
        {s.data && !realKinds.length && (
          <div className="glass flex gap-3 border-amber-400/30 p-4 text-sm">
            <AlertTriangle className="h-5 w-5 shrink-0 text-amber-300" />
            <p>Hech qanday haqiqiy supplier adapteri ulanmagan. Barcha Stars, Gift va Premium buyurtmalari <b>qo&apos;lda bajarish</b> navbatiga tushadi.
              Adapter supplierning rasmiy API hujjati va kalitlari asosida kodda yoziladi. Bu yerdan soxta supplier qo&apos;shib bo&apos;lmaydi.</p>
          </div>
        )}
        <button className="btn-ghost w-full" onClick={add}><Plus className="h-4 w-4" />Supplier qo&apos;shish</button>
        {s.loading && !s.data ? <Skeleton className="h-32" /> : s.error ? <ErrorState text={adminErr(s.error)} onRetry={s.reload} />
          : !s.data!.results.length ? <p className="text-center text-sm text-white/50">Supplierlar yo&apos;q. Birinchi buyurtmada «Manual» avtomatik yaratiladi.</p>
          : s.data!.results.map((x) => (
            <div key={x.id} className={`glass space-y-2 p-4 ${x.is_active ? "" : "opacity-60"}`}>
              <div className="flex items-start justify-between gap-2">
                <div><p className="font-semibold">{x.name} <span className="text-xs text-white/45">/{x.slug}</span></p>
                  <p className="text-xs text-white/60">Turi: {x.kind} · ustuvorlik {x.priority}</p>
                  {!x.adapter_available && <p className="text-xs text-rose-300">Bu tur uchun adapter yo&apos;q: buyurtmalar qo&apos;lda bajariladi</p>}</div>
                <button className={`rounded-lg px-2.5 py-1 text-xs ${x.is_active ? "bg-emerald-500/15 text-emerald-300" : "bg-white/10 text-white/50"}`} onClick={() => toggle(x)}>{x.is_active ? "Faol" : "O'chiq"}</button>
              </div>
              <p className="text-xs text-white/50">{Object.entries(x.tx_counts).map(([k, n]) => `${TX[k] ?? k}: ${n}`).join(" · ")}</p>
              {x.kind !== "manual" && (
                <div className="flex items-center gap-2"><button className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => balance(x)}><Wallet className="h-3.5 w-3.5" />Balans</button>
                  {balances[x.id] && <span className="text-xs">{balances[x.id]}</span>}</div>
              )}
            </div>
          ))}
        <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
      </div>
    </SuperOnly>
  );
}

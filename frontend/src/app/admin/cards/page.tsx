"use client";
import { Plus, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { ActionDialog, adminErr, SuperOnly, type DialogSpec } from "@/components/admin";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api, ApiError } from "@/services/api";
import { parseAmount, uzs } from "@/services/format";
import type { AdminCard } from "@/types";

const optNum = (raw?: string) => {
  if (!raw?.trim()) return undefined;
  const n = parseAmount(raw);
  if (n === null) throw new ApiError("bad_number", "Limit butun son bo'lishi kerak.", 400);
  return n;
};

export default function AdminCards() {
  const toast = useToast();
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const c = useAsync(() => api<AdminCard[]>("/api/admin/cards/"));

  const add = () => setDialog({
    title: "Karta qo'shish", confirm: "Qo'shish",
    fields: [
      { name: "name", label: "Nomi (masalan: Asosiy Humo)", required: true }, { name: "bank_name", label: "Bank", required: true },
      { name: "card_number", label: "Karta raqami (16 raqam)", type: "number", required: true }, { name: "holder_name", label: "Karta egasi", required: true },
      { name: "instructions", label: "Mijoz uchun izoh (ixtiyoriy)" },
      { name: "min_payment", label: "Minimal to'lov (ixtiyoriy)", type: "number" }, { name: "max_payment", label: "Maksimal to'lov (ixtiyoriy)", type: "number" },
    ],
    run: async (v) => {
      await api("/api/admin/cards/", { method: "POST", body: {
        name: v.name.trim(), bank_name: v.bank_name.trim(), card_number: v.card_number.replace(/\s/g, ""), holder_name: v.holder_name.trim(),
        instructions: v.instructions?.trim() ?? "", min_payment: optNum(v.min_payment) ?? null, max_payment: optNum(v.max_payment) ?? null,
        is_default: !c.data?.length,
      } });
      c.reload();
    },
  });
  const patch = async (x: AdminCard, body: Partial<AdminCard>) => {
    try { await api(`/api/admin/cards/${x.id}/`, { method: "PATCH", body }); c.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const setDefault = async (x: AdminCard) => {
    try { await api(`/api/admin/cards/${x.id}/set-default/`, { method: "POST" }); c.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const del = (x: AdminCard) => setDialog({
    title: "Kartani o'chirish", danger: true, confirm: "O'chirish",
    text: "Depozitlar bog'langan kartani o'chirib bo'lmaydi: uni «faol emas» qiling, mijozlar uni boshqa ko'rmaydi.",
    run: async () => { await api(`/api/admin/cards/${x.id}/`, { method: "DELETE" }); c.reload(); },
  });

  return (
    <SuperOnly>
      <div className="space-y-3">
        <button className="btn-primary w-full" onClick={add}><Plus className="h-4 w-4" />Karta qo&apos;shish</button>
        {c.loading && !c.data ? <Skeleton className="h-32" /> : c.error ? <ErrorState text={adminErr(c.error)} onRetry={c.reload} />
          : !c.data!.length ? <EmptyState title="Kartalar yo'q" hint="Mijozlar balansni to'ldira olishi uchun kamida bitta faol karta kerak." />
          : c.data!.map((x) => (
            <div key={x.id} className={`glass space-y-2 p-4 ${x.is_active ? "" : "opacity-60"}`}>
              <div className="flex items-start justify-between">
                <div><p className="font-semibold">{x.name} {x.is_default && <span className="ml-1 text-xs text-gold-300">asosiy</span>}</p>
                  <p className="text-sm text-white/60">{x.bank_name} · {x.holder_name}</p>
                  <p className="font-mono text-sm tracking-wider">{x.card_number.replace(/(.{4})/g, "$1 ").trim()}</p>
                  {(x.min_payment || x.max_payment) && <p className="text-xs text-white/45">Limit: {x.min_payment ? uzs(x.min_payment) : "—"} … {x.max_payment ? uzs(x.max_payment) : "—"}</p>}</div>
                <button onClick={() => del(x)} aria-label="O'chirish"><Trash2 className="h-4 w-4 text-rose-300" /></button>
              </div>
              <div className="flex gap-2">
                <button className={`rounded-lg px-3 py-1.5 text-xs ${x.is_active ? "bg-emerald-500/15 text-emerald-300" : "bg-white/10 text-white/50"}`} disabled={x.is_default && x.is_active}
                  onClick={() => patch(x, { is_active: !x.is_active })}>{x.is_active ? "Faol" : "Faol emas"}</button>
                {!x.is_default && x.is_active && <button className="rounded-lg bg-white/5 px-3 py-1.5 text-xs" onClick={() => setDefault(x)}><Star className="mr-1 inline h-3 w-3" />Asosiy qilish</button>}
              </div>
            </div>
          ))}
        <p className="text-xs text-white/45">Asosiy kartani o&apos;chirishdan oldin boshqa kartani asosiy qiling.</p>
        <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
      </div>
    </SuperOnly>
  );
}

"use client";
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { ActionDialog, adminErr, SuperOnly, type DialogSpec } from "@/components/admin";
import { ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api, ApiError } from "@/services/api";
import { parseAmount, uzs } from "@/services/format";
import type { AdminGift, StarsPackage } from "@/types";

type Settings = Record<string, number | null>;
const FIELDS: [string, string][] = [
  ["stars_unit_price", "1 Stars narxi (so'm)"], ["stars_min_qty", "Stars minimal miqdor"], ["stars_max_qty", "Stars maksimal miqdor"],
  ["premium_1m_price", "Premium 1 oy"], ["premium_3m_price", "Premium 3 oy"], ["premium_6m_price", "Premium 6 oy"], ["premium_12m_price", "Premium 12 oy"],
  ["min_deposit", "Minimal depozit"], ["max_deposit", "Maksimal depozit"], ["supplier_low_balance", "Supplier balansi ogohlantirish chegarasi"],
  ["nft_fee_percent", "NFT bozor komissiyasi (%)"], ["min_withdrawal", "Minimal pul yechish (so'm)"], ["nft_transfer_stars", "NFT o'tkazish to'lovi (Stars)"], ["gift_markup_percent", "Gift ustamasi (%)"],
  ["ton_cost_uzs", "1 TON sizga necha so'mga tushadi (0 = avtomatik kurs)"],
  ["premium_1m_cost", "Premium 1 oy tannarxi (faqat foyda hisobi uchun, mijoz narxi o'zgarmaydi)"],
];
const num = (raw: string) => { const n = parseAmount(raw); if (n === null) throw new ApiError("bad_number", "Butun musbat son kiriting.", 400); return n; };

function SettingsForm() {
  const toast = useToast();
  const s = useAsync(() => api<Settings>("/api/admin/settings/"));
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (s.data) setDraft(Object.fromEntries(Object.entries(s.data).map(([k, v]) => [k, v === null ? "" : String(v)]))); }, [s.data]);
  if (s.loading && !s.data) return <Skeleton className="h-72" />;
  if (s.error || !s.data) return <ErrorState text={adminErr(s.error)} onRetry={s.reload} />;
  const changed = FIELDS.filter(([k]) => draft[k] !== undefined && draft[k] !== (s.data![k] === null ? "" : String(s.data![k])));

  async function save() {
    const body: Record<string, number> = {};
    for (const [k, label] of changed) {
      const n = parseAmount(draft[k] ?? "");
      if (n === null) { toast("err", `${label}: butun son kiriting`); return; }
      body[k] = n;
    }
    setBusy(true);
    try { await api("/api/admin/settings/", { method: "PUT", body }); toast("ok", "Narxlar saqlandi"); s.reload(); }
    catch (e) { toast("err", adminErr(e)); } finally { setBusy(false); }
  }
  return (
    <section className="glass space-y-3 p-4">
      <h2 className="font-semibold">Narxlar va chegaralar</h2>
      {FIELDS.map(([k, label]) => (
        <label key={k} className="block space-y-1 text-sm">
          <span className="text-white/60">{label}{s.data![k] === null && <span className="ml-1 text-amber-300">· belgilanmagan</span>}</span>
          <input className="input !py-2.5" inputMode="numeric" value={draft[k] ?? ""} onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))} />
        </label>
      ))}
      <button className="btn-primary w-full" disabled={busy || !changed.length} onClick={save}>{changed.length ? `Saqlash (${changed.length})` : "O'zgarish yo'q"}</button>
      <p className="text-xs text-white/45">Yangi narx faqat yangi buyurtmalarga ta&apos;sir qiladi: har bir buyurtma o&apos;z narxini yaratilgan paytda saqlaydi.</p>
    </section>
  );
}

function Packages({ setDialog }: { setDialog: (d: DialogSpec) => void }) {
  const toast = useToast();
  const p = useAsync(() => api<StarsPackage[]>("/api/admin/stars-packages/"));
  const add = () => setDialog({
    title: "Stars paketi qo'shish", confirm: "Qo'shish",
    fields: [{ name: "quantity", label: "Stars miqdori", type: "number", required: true }, { name: "sort_order", label: "Tartib (kichigi birinchi)", type: "number", placeholder: "100" }],
    run: async (v) => { await api("/api/admin/stars-packages/", { method: "POST", body: { quantity: num(v.quantity), sort_order: v.sort_order ? num(v.sort_order) : 100 } }); p.reload(); },
  });
  const toggle = async (x: StarsPackage) => {
    try { await api(`/api/admin/stars-packages/${x.id}/`, { method: "PATCH", body: { is_active: !x.is_active } }); p.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const del = (x: StarsPackage) => setDialog({ title: `${x.quantity} Stars paketini o'chirish`, confirm: "O'chirish", danger: true,
    run: async () => { await api(`/api/admin/stars-packages/${x.id}/`, { method: "DELETE" }); p.reload(); } });
  return (
    <section className="glass space-y-3 p-4">
      <div className="flex items-center justify-between"><h2 className="font-semibold">Stars paketlari</h2><button className="btn-ghost !px-3 !py-1.5 text-sm" onClick={add}><Plus className="h-4 w-4" />Qo&apos;shish</button></div>
      {p.loading && !p.data ? <Skeleton /> : p.error ? <ErrorState text={adminErr(p.error)} onRetry={p.reload} /> : !p.data!.length ? <p className="text-sm text-white/50">Paketlar yo&apos;q</p> :
        <div className="divide-y divide-white/5">{p.data!.map((x) => (
          <div key={x.id} className="flex items-center gap-3 py-2 text-sm">
            <span className="flex-1">{x.quantity} Stars <span className="text-xs text-white/40">· tartib {x.sort_order}</span></span>
            <button className={`rounded-lg px-2.5 py-1 text-xs ${x.is_active ? "bg-emerald-500/15 text-emerald-300" : "bg-white/10 text-white/50"}`} onClick={() => toggle(x)}>{x.is_active ? "Faol" : "O'chiq"}</button>
            <button onClick={() => del(x)} aria-label="O'chirish"><Trash2 className="h-4 w-4 text-rose-300" /></button>
          </div>))}</div>}
    </section>
  );
}

const GIFT_FIELDS = (g?: AdminGift) => [
  { name: "name", label: "Nomi", required: !g, placeholder: g?.name }, { name: "price", label: "Narx (so'm)", type: "number" as const, required: !g, placeholder: g ? String(g.price) : "" },
  { name: "category", label: "Kategoriya", placeholder: g?.category }, { name: "supplier_ref", label: "Supplier ID (gift kodi)", placeholder: g?.supplier_ref },
  { name: "image_url", label: "Rasm URL (https://…)", placeholder: g?.image_url }, { name: "description", label: "Tavsif", placeholder: g?.description },
];

function Gifts({ setDialog }: { setDialog: (d: DialogSpec) => void }) {
  const toast = useToast();
  const g = useAsync(() => api<AdminGift[]>("/api/admin/gifts/"));
  const body = (v: Record<string, string>) => {
    const out: Record<string, unknown> = {};
    for (const k of ["name", "category", "supplier_ref", "image_url", "description"]) if (v[k]?.trim()) out[k] = v[k].trim();
    if (v.price?.trim()) out.price = num(v.price);
    return out;
  };
  const add = () => setDialog({ title: "Gift qo'shish", confirm: "Qo'shish", fields: GIFT_FIELDS(),
    run: async (v) => { await api("/api/admin/gifts/", { method: "POST", body: body(v) }); g.reload(); } });
  const edit = (x: AdminGift) => setDialog({ title: `${x.name}: tahrirlash`, text: "Bo'sh qoldirilgan maydon o'zgarmaydi.", confirm: "Saqlash", fields: GIFT_FIELDS(x),
    run: async (v) => { await api(`/api/admin/gifts/${x.id}/`, { method: "PATCH", body: body(v) }); g.reload(); } });
  const toggle = async (x: AdminGift) => {
    try { await api(`/api/admin/gifts/${x.id}/`, { method: "PATCH", body: { is_available: !x.is_available } }); g.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const auto = async (x: AdminGift) => {
    try { await api(`/api/admin/gifts/${x.id}/`, { method: "PATCH", body: { auto_price: true } }); g.reload(); } catch (e) { toast("err", adminErr(e)); }
  };
  const sync = async () => {
    try { const r = await api<{ listed: number; created: number }>("/api/admin/gifts/sync/", { method: "POST" }); toast("ok", `Telegram: ${r.listed} ta gift, ${r.created} tasi yangi`); g.reload(); }
    catch (e) { toast("err", adminErr(e)); }
  };
  const del = (x: AdminGift) => setDialog({ title: `${x.name}: o'chirish`, text: "Buyurtmasi bor giftni o'chirib bo'lmaydi, uni «mavjud emas» qiling.", confirm: "O'chirish", danger: true,
    run: async () => { await api(`/api/admin/gifts/${x.id}/`, { method: "DELETE" }); g.reload(); } });
  return (
    <section className="glass space-y-3 p-4">
      <div className="flex items-center justify-between"><h2 className="font-semibold">Gift katalogi</h2><button className="btn-ghost ml-auto mr-2 !px-3 !py-1.5 text-sm" onClick={sync}>Telegram&apos;dan yangilash</button><button className="btn-ghost !px-3 !py-1.5 text-sm" onClick={add}><Plus className="h-4 w-4" />Qo&apos;shish</button></div>
      {g.loading && !g.data ? <Skeleton /> : g.error ? <ErrorState text={adminErr(g.error)} onRetry={g.reload} /> : !g.data!.length ? <p className="text-sm text-white/50">Giftlar yo&apos;q</p> :
        <div className="divide-y divide-white/5">{g.data!.map((x) => (
          <div key={x.id} className="flex items-center gap-3 py-2 text-sm">
            <button className="min-w-0 flex-1 text-left" onClick={() => edit(x)}><p className="truncate">{x.name}</p><p className="text-xs text-white/45">{uzs(x.price)}{x.category ? ` · ${x.category}` : ""}{x.star_count ? ` · ${x.auto_price ? "avto narx" : "qo'lda narx"}` : ""}{x.in_stock ? "" : " · Telegram'da yo'q"}</p></button>
            {x.star_count && !x.auto_price ? <button className="rounded-lg bg-white/10 px-2.5 py-1 text-xs text-white/65" onClick={() => auto(x)}>Avto</button> : null}
            <button className={`rounded-lg px-2.5 py-1 text-xs ${x.is_available ? "bg-emerald-500/15 text-emerald-300" : "bg-white/10 text-white/50"}`} onClick={() => toggle(x)}>{x.is_available ? "Mavjud" : "Yo'q"}</button>
            <button onClick={() => del(x)} aria-label="O'chirish"><Trash2 className="h-4 w-4 text-rose-300" /></button>
          </div>))}</div>}
    </section>
  );
}

export default function AdminPrices() {
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  return (
    <SuperOnly>
      <div className="space-y-4">
        <SettingsForm />
        <Packages setDialog={setDialog} />
        <Gifts setDialog={setDialog} />
        <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
      </div>
    </SuperOnly>
  );
}

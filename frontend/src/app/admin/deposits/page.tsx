"use client";
import { Check, FileText, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ActionDialog, adminErr, Chips, MoreButton, SearchBox, usePaged, who, type DialogSpec } from "@/components/admin";
import { EmptyState, ErrorState, Skeleton, StatusBadge } from "@/components/ui";
import { useToast } from "@/hooks/useToast";
import { api, getToken } from "@/services/api";
import { dateTime, uzs } from "@/services/format";
import type { AdminDeposit } from "@/types";

type St = "under_review" | "pending" | "approved" | "rejected" | "";
const STATUSES: [St, string][] = [["under_review", "Tekshiruvda"], ["pending", "Chek kutilmoqda"], ["approved", "Tasdiqlangan"], ["rejected", "Rad etilgan"], ["", "Hammasi"]];

type Receipt = { url: string; pdf: boolean };

/** Receipts are private: fetched with the bearer token and shown from a local object URL, never a public link. */
async function fetchReceipt(id: string): Promise<Receipt> {
  const res = await fetch(`/api/admin/deposits/${id}/receipt/`, { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) throw new Error("receipt");
  const blob = await res.blob();
  return { url: URL.createObjectURL(blob), pdf: blob.type === "application/pdf" };
}

function ReceiptViewer({ r, onClose }: { r: Receipt | null; onClose: () => void }) {
  if (!r) return null;
  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/90 p-4" onClick={onClose}>
      <button className="btn-ghost mb-3 self-end !py-2"><X className="h-4 w-4" />Yopish</button>
      {r.pdf ? <iframe src={r.url} className="w-full flex-1 rounded-xl bg-white" title="Chek" />
        : /* eslint-disable-next-line @next/next/no-img-element */ <img src={r.url} alt="Chek" className="mx-auto max-h-full max-w-full flex-1 object-contain" />}
    </div>
  );
}

export default function AdminDeposits() {
  const toast = useToast();
  const [status, setStatus] = useState<St>("under_review");
  const [q, setQ] = useState("");
  const [dialog, setDialog] = useState<DialogSpec | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const closeReceipt = () => { if (receipt) URL.revokeObjectURL(receipt.url); setReceipt(null); };
  const list = usePaged<AdminDeposit>(`/api/admin/deposits/?status=${status}&q=${encodeURIComponent(q)}`);

  const approve = (d: AdminDeposit) => setDialog({
    title: "Depozitni tasdiqlash", confirm: "Tasdiqlash",
    text: `${who(d)} hisobiga ${uzs(d.amount)} tushadi. Chekni va bank hisobingizdagi tushumni tekshirganingizga ishonch hosil qiling.`,
    run: async () => {
      const r = await api<AdminDeposit & { credited_now: boolean }>(`/api/admin/deposits/${d.id}/approve/`, { method: "POST" });
      list.replace((x) => x.id === d.id, r);
      toast("ok", r.credited_now ? "Balans to'ldirildi" : "Avval tasdiqlangan edi");
    },
  });
  const reject = (d: AdminDeposit) => setDialog({
    title: "Depozitni rad etish", confirm: "Rad etish", danger: true,
    fields: [{ name: "reason", label: "Sabab (mijozga yuboriladi)", placeholder: "Masalan: chek summasi mos emas", required: true }],
    run: async (v) => {
      const r = await api<AdminDeposit>(`/api/admin/deposits/${d.id}/reject/`, { method: "POST", body: { reason: v.reason.trim() } });
      list.replace((x) => x.id === d.id, r); toast("ok", "Rad etildi");
    },
  });

  return (
    <div className="space-y-3">
      <Chips value={status} options={STATUSES} onChange={setStatus} />
      <SearchBox onSearch={setQ} />
      {list.error ? <ErrorState text={adminErr(list.error)} onRetry={list.reload} />
        : list.loading && !list.items.length ? <Skeleton className="h-32" />
        : !list.items.length ? <EmptyState title="Depozitlar yo'q" />
        : list.items.map((d) => (
          <div key={d.id} className="glass space-y-2 p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-lg font-semibold">{uzs(d.amount)}</p>
                <Link href={`/admin/users/${d.user_id}`} className="text-sm text-electric-400">{who(d)}</Link>
                <p className="text-xs text-white/50">{d.card_name} ··{d.card_last4} · {dateTime(d.created_at)}</p>
                {d.reject_reason && <p className="text-xs text-rose-300">Sabab: {d.reject_reason}</p>}
              </div>
              <StatusBadge status={d.status} />
            </div>
            <div className="flex flex-wrap gap-2">
              {d.has_receipt && <button className="btn-ghost !px-3 !py-2 text-sm" onClick={() => fetchReceipt(d.id).then(setReceipt).catch(() => toast("err", "Chekni ochib bo'lmadi"))}><FileText className="h-4 w-4" />Chek</button>}
              {d.status === "under_review" && <button className="btn-primary !px-3 !py-2 text-sm" onClick={() => approve(d)}><Check className="h-4 w-4" />Tasdiqlash</button>}
              {(d.status === "under_review" || d.status === "pending") && <button className="btn-ghost !px-3 !py-2 text-sm text-rose-300" onClick={() => reject(d)}><X className="h-4 w-4" />Rad etish</button>}
            </div>
          </div>
        ))}
      <MoreButton shown={list.items.length} count={list.count} loading={list.loading} onMore={list.more} />
      <ActionDialog spec={dialog} onClose={() => setDialog(null)} />
      <ReceiptViewer r={receipt} onClose={closeReceipt} />
    </div>
  );
}

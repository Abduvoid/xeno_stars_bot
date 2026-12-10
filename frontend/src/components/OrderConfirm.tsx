"use client";
import { Loader2, Wallet } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api, errText } from "@/services/api";
import { uzs } from "@/services/format";
import type { Order, WalletInfo } from "@/types";
import type { Confirmed } from "@/components/RecipientStep";

/** One idempotency key per mounted confirmation: double taps / retries cannot create a second order. */
export function OrderConfirm({ title, total, path, extra, to, onDone }: { title: string; total: number; path: string; extra: Record<string, unknown>; to: Confirmed; onDone: (o: Order) => void }) {
  const toast = useToast();
  const wallet = useAsync(() => api<WalletInfo>("/api/wallet/"));
  const key = useMemo(() => crypto.randomUUID().replace(/-/g, ""), [title, total, to.username, JSON.stringify(extra)]);
  const [busy, setBusy] = useState(false);
  if (wallet.loading) return <Skeleton className="h-44" />;
  const bal = wallet.data?.balance ?? 0;
  const enough = bal >= total;

  async function submit() {
    if (busy) return;
    setBusy(true);
    try {
      const o = await api<Order>(path, { method: "POST", body: { recipient_username: to.username, idempotency_key: key, confirm_unverified: to.unverified, ...extra } });
      onDone(o);
    } catch (e) { toast("err", errText(e)); setBusy(false); }
  }
  return (
    <div className="card enter space-y-3 p-4">
      <div className="flex items-center justify-between">
        <p className="label">Buyurtma</p><p className="font-display text-[15px] font-bold">{title}</p>
      </div>
      <div className="space-y-2 rounded-2xl bg-ink-900 p-3.5 text-sm">
        <Row k="Qabul qiluvchi" v={`@${to.username}`} />
        <Row k="Balansingiz" v={uzs(bal)} />
        <Row k="Qoladi" v={enough ? uzs(bal - total) : "—"} />
        <div className="my-1 border-t border-dashed border-white/10" />
        <div className="flex items-center justify-between"><span className="text-white/55">Jami</span><span className="gold-text text-[20px]">{uzs(total)}</span></div>
      </div>
      {enough ? (
        <button className="btn-primary w-full text-[15px]" disabled={busy} onClick={submit}>
          {busy ? <Loader2 className="spin-slow h-5 w-5" /> : null}{busy ? "Yuborilmoqda…" : `To'lash · ${uzs(total)}`}
        </button>
      ) : (
        <>
          <p className="rounded-xl bg-rose-400/10 px-3 py-2 text-center text-[13px] text-rose-300">Balans yetarli emas — yana <b>{uzs(total - bal)}</b> kerak</p>
          <Link href="/wallet?topup=1" className="btn-primary w-full"><Wallet className="h-4 w-4" />Balansni to&apos;ldirish</Link>
        </>
      )}
    </div>
  );
}
const Row = ({ k, v }: { k: string; v: string }) => <div className="flex justify-between gap-3"><span className="text-white/50">{k}</span><span className="truncate font-medium">{v}</span></div>;

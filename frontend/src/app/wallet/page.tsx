"use client";
import { ArrowDownLeft, ArrowUpRight, Loader2, Plus, Upload } from "lucide-react";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Ico } from "@/components/TgEmoji";
import { CopyButton, EmptyState, ErrorState, PageTitle, Skeleton, StatusBadge } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api, errText } from "@/services/api";
import { dateTime, parseAmount, uzs } from "@/services/format";
import type { Card, Deposit, PublicSettings, Tx, WalletInfo } from "@/types";

// Shortcut suggestions only (any amount can be typed); filtered by the admin's limits.
const QUICK = [10_000, 25_000, 50_000, 100_000, 250_000, 500_000];
const presetsFor = (min: number, max: number) => QUICK.filter((v) => v >= min && v <= max);

function TopUp({ onDone }: { onDone: () => void }) {
  const toast = useToast();
  const cards = useAsync(() => api<Card[]>("/api/cards/"));
  const prices = useAsync(() => api<PublicSettings>("/api/public/settings/", { auth: false }));
  const [amount, setAmount] = useState("");
  const [cardId, setCardId] = useState<number | null>(null);
  const [deposit, setDeposit] = useState<Deposit | null>(null);
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const n = parseAmount(amount);
  const p = prices.data;
  const card = cards.data?.find((c) => c.id === (cardId ?? cards.data?.find((x) => x.is_default)?.id ?? cards.data?.[0]?.id));
  const invalid = n === null || (p ? n < p.min_deposit || n > p.max_deposit : true);

  async function create() {
    if (!card || n === null) return;
    setBusy(true);
    try { setDeposit(await api<Deposit>("/api/wallet/topup/", { method: "POST", body: { card_id: card.id, amount: n } })); onDone(); }
    catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  }
  async function upload(f: File) {
    if (!deposit) return;
    setBusy(true);
    const form = new FormData(); form.append("receipt", f);
    try { await api(`/api/wallet/deposits/${deposit.id}/receipt/`, { method: "POST", form }); toast("ok", "Chek yuborildi. Admin tekshiradi."); setDeposit({ ...deposit, status: "under_review" }); onDone(); }
    catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  }

  async function check() {
    if (!deposit) return;
    setBusy(true);
    try {
      let d = await api<Deposit>(`/api/wallet/deposits/${deposit.id}/`);
      if (d.status === "pending" && !d.auto_confirm) {
        d = await api<Deposit>(`/api/wallet/deposits/${deposit.id}/paid/`, { method: "POST" });
        toast("ok", "So'rovingiz adminga yuborildi. Tasdiqlangach balans to'ladi.");
      } else if (d.status === "pending") toast("err", "To'lov hali tushmadi. 1–2 daqiqadan so'ng qayta tekshiring.");
      else if (d.status === "under_review") toast("ok", "To'lov tekshirilmoqda. Tasdiqlangach xabar keladi.");
      setDeposit(d);
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  }
  async function cancelRequest() {
    if (!deposit) return;
    try { await api(`/api/wallet/deposits/${deposit.id}/cancel/`, { method: "POST" }); toast("ok", "Bekor qilindi"); setDeposit(null); onDone(); }
    catch (e) { toast("err", errText(e)); }
  }

  // Watch the open request: it closes itself when the money is credited, rejected or the deadline passes.
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!deposit || !["pending", "under_review"].includes(deposit.status)) return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    const poll = setInterval(async () => {
      try {
        const d = await api<Deposit>(`/api/wallet/deposits/${deposit.id}/`);
        if (d.status === deposit.status) return;
        setDeposit(d); onDone();
        if (d.status === "approved") toast("ok", `Balansga ${uzs(d.amount)} qo'shildi`);
      } catch { /* keep polling */ }
    }, 5000);
    return () => { clearInterval(tick); clearInterval(poll); };
  }, [deposit, onDone, toast]);

  if (cards.loading || prices.loading) return <Skeleton className="h-64" />;
  if (cards.error || prices.error) return <ErrorState text="Ma'lumotlarni yuklab bo'lmadi" onRetry={() => { cards.reload(); prices.reload(); }} />;
  if (!cards.data!.length) return <EmptyState title="Hozircha faol karta yo'q" hint="Admin bilan bog'laning." />;

  if (deposit) {
    const end = deposit.expires_at ? new Date(deposit.expires_at).getTime() : 0;
    const left = Math.max(0, Math.floor((end - now) / 1000));
    const hhmmss = (t: string | null | undefined) => (t ? new Date(t).toLocaleTimeString("uz-UZ", { timeZone: "Asia/Tashkent", hour12: false }) : "");
    const open = deposit.status === "pending" || deposit.status === "under_review";
    const finished = !open;
    return (
      <div className="card enter space-y-3 p-5">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-2 font-semibold"><Ico slot="ok" size={20} fallback={null} />To&apos;lov so&apos;rovi #{deposit.number}</p>
          <StatusBadge status={deposit.status} />
        </div>
        <div className="flex items-center justify-between rounded-xl bg-gold-400/10 p-3">
          <span className="text-sm">Miqdori: <b className="text-lg text-gold-300">{uzs(deposit.amount)}</b></span>
          <CopyButton value={String(deposit.amount)} label="Summa" />
        </div>
        <p className="text-sm text-white/60">{deposit.bank_name} · {deposit.holder_name}</p>
        <div className="flex items-center justify-between">
          <p className="font-display text-xl tracking-wider">{(deposit.card_number || "").replace(/(.{4})/g, "$1 ").trim()}</p>
          <CopyButton value={deposit.card_number || ""} label="Karta" />
        </div>
        {deposit.auto_confirm && open && <div className="rounded-xl border border-amber-400/40 bg-amber-400/10 p-3 text-sm text-amber-100">
          <p className="font-semibold">Diqqat: aynan {uzs(deposit.amount)} o&apos;tkazing
            {deposit.requested_amount && deposit.requested_amount !== deposit.amount ? ` (${uzs(deposit.requested_amount)} emas!)` : ""}</p>
          <p className="mt-1 text-amber-100/80">Boshqa summa o&apos;tkazilsa, balans avtomatik to&apos;lmaydi. Pul tushishi bilan balans o&apos;zi to&apos;ldiriladi.</p></div>}
        {deposit.status === "pending" && <div className="rounded-xl border border-rose-400/30 bg-rose-400/10 p-3 text-sm">
          <p className="font-semibold">Muddat: {hhmmss(deposit.created_at)} — {hhmmss(deposit.expires_at)} (Toshkent)</p>
          <p className="text-white/70">Qoldi: <b>{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</b>. Undan keyin avtomatik bekor qilinadi.</p>
        </div>}
        {deposit.status === "under_review" && <p className="flex items-center gap-2 text-sm text-sky-200"><Loader2 className="h-4 w-4 animate-spin" />Admin tekshirmoqda…</p>}
        {deposit.status === "expired" && <p className="text-sm text-rose-200">Muddat tugadi. Pul o&apos;tkazgan bo&apos;lsangiz, admin bilan bog&apos;laning.</p>}
        <input ref={file} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        {deposit.status === "pending" && (<>
          <button className="btn-primary w-full !bg-emerald-600" disabled={busy} onClick={check}>To&apos;lovni tekshirish</button>
          <div className="grid grid-cols-2 gap-2">
            <button className="btn-ghost" disabled={busy} onClick={() => file.current?.click()}><Upload className="h-4 w-4" />Chek</button>
            <button className="btn-ghost !text-rose-300" disabled={busy} onClick={cancelRequest}>Bekor qilish</button>
          </div>
        </>)}
        {finished && <button className="btn-ghost w-full" onClick={() => { setDeposit(null); setAmount(""); }}>Yopish</button>}
      </div>
    );
  }

  const single = cards.data!.length === 1;
  return (
    <div className="glass space-y-4 p-5">
      <label className="text-sm text-white/60">Summa (so&apos;m)</label>
      <input className="input text-lg" inputMode="numeric" placeholder="50 000" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <div className="flex flex-wrap gap-2">{(p ? presetsFor(p.min_deposit, p.max_deposit) : []).map((v) => <button key={v} className="btn-ghost !px-3 !py-1.5 text-sm" onClick={() => setAmount(String(v))}>{uzs(v)}</button>)}</div>
      {!single && <>
      <p className="text-sm text-white/60">To&apos;lov kartasi</p>
      <div className="space-y-2">{cards.data!.map((c) => (
        <button key={c.id} onClick={() => setCardId(c.id)} className={`w-full rounded-xl border p-3 text-left transition ${card?.id === c.id ? "border-electric-500 bg-electric-500/10 shadow-glow" : "border-white/10 bg-white/5"}`}>
          <span className="font-medium">{c.name}</span> <span className="text-sm text-white/60">· {c.bank_name} · ****{c.card_number.slice(-4)}</span>
        </button>))}</div>
      </>}
      <button className="btn-primary w-full" disabled={invalid || busy} onClick={create}>To&apos;lov so&apos;rovini yaratish</button>
    </div>
  );
}

function WalletInner() {
  const toast = useToast();
  const wallet = useAsync(() => api<WalletInfo>("/api/wallet/"));
  const deposits = useAsync(() => api<Deposit[]>("/api/wallet/deposits/"));
  const txs = useAsync(() => api<Tx[]>("/api/wallet/transactions/"));
  const [open, setOpen] = useState(useSearchParams().get("topup") === "1");
  const refresh = () => { wallet.reload(); deposits.reload(); txs.reload(); };

  async function cancel(id: string) {
    try { await api(`/api/wallet/deposits/${id}/cancel/`, { method: "POST" }); toast("ok", "Bekor qilindi"); refresh(); }
    catch (e) { toast("err", errText(e)); }
  }
  return (
    <div className="space-y-5">
      <PageTitle>Hamyon</PageTitle>
      <div className="glass p-5">
        <p className="text-sm text-white/60">Joriy balans</p>
        {wallet.loading ? <Skeleton className="mt-2 h-10 w-48" /> : wallet.error ? <ErrorState text="Yuklanmadi" onRetry={wallet.reload} /> : <p className="gold-text mt-1 text-4xl">{uzs(wallet.data!.balance)}</p>}
        <button className="btn-primary mt-4" onClick={() => setOpen((o) => !o)}><Plus className="h-4 w-4" />Balansni to&apos;ldirish</button>
      </div>
      {open && <div className="enter"><TopUp onDone={refresh} /></div>}

      <section className="space-y-2"><h2 className="font-semibold">Depozitlar</h2>
        {deposits.loading ? <Skeleton /> : deposits.error ? <ErrorState text="Yuklanmadi" onRetry={deposits.reload} /> :
          !deposits.data!.length ? <EmptyState title="Depozitlar yo'q" /> :
          deposits.data!.map((d) => (
            <div key={d.id} className="glass flex items-center justify-between gap-3 p-3">
              <div><p className="font-semibold">{uzs(d.amount)}</p><p className="text-xs text-white/50">{d.card_name} ****{d.card_last4} · {dateTime(d.created_at)}</p>
                {d.reject_reason && <p className="text-xs text-rose-300">{d.reject_reason}</p>}</div>
              <div className="flex flex-col items-end gap-1"><StatusBadge status={d.status} />
                {d.status === "pending" && <button className="text-xs text-white/60 underline" onClick={() => cancel(d.id)}>Bekor qilish</button>}</div>
            </div>))}
      </section>

      <section className="space-y-2"><h2 className="font-semibold">Tranzaksiyalar</h2>
        {txs.loading ? <Skeleton /> : txs.error ? <ErrorState text="Yuklanmadi" onRetry={txs.reload} /> :
          !txs.data!.length ? <EmptyState title="Tranzaksiyalar yo'q" /> :
          txs.data!.map((t) => (
            <div key={t.id} className="glass flex items-center gap-3 p-3">
              {t.amount > 0 ? <ArrowDownLeft className="h-5 w-5 text-emerald-400" /> : <ArrowUpRight className="h-5 w-5 text-rose-400" />}
              <div className="flex-1"><p className="text-sm font-medium capitalize">{t.tx_type}</p><p className="text-xs text-white/50">{dateTime(t.created_at)}</p></div>
              <div className="text-right"><p className={t.amount > 0 ? "text-emerald-300" : "text-rose-300"}>{t.amount > 0 ? "+" : ""}{uzs(t.amount)}</p><p className="text-xs text-white/40">{uzs(t.balance_after)}</p></div>
            </div>))}
      </section>
    </div>
  );
}

export default function WalletPage() { return <Suspense><WalletInner /></Suspense>; }

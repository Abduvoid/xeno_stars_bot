"use client";
import { useEffect, useState } from "react";
import { PageTitle, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { parseAmount, uzs } from "@/services/format";
import { MyNfts } from "@/features/market/MyNfts";
import { STATUS_LABEL, type Listing, type Withdrawals } from "@/features/market/types";
import { marketErr, NftCard, NftGrid, Sheet, Winter } from "@/features/market/ui";

type Tab = "shop" | "mine" | "deals" | "money";
const TABS: [Tab, string][] = [["shop", "Bozor"], ["mine", "NFT'larim"], ["deals", "Bitimlar"], ["money", "Pul yechish"]];
const Note = ({ children }: { children: React.ReactNode }) => <p className="frost rounded-2xl p-4 text-center text-[13px] text-sky-100/70">{children}</p>;

function Shop() {
  const toast = useToast();
  const { profile } = useAuth();
  const s = useAsync(() => api<{ items: Listing[] }>("/api/market/listings/"));
  const [pick, setPick] = useState<Listing | null>(null);
  const [busy, setBusy] = useState(false);
  async function buy(x: Listing) {
    setBusy(true);
    try { await api(`/api/market/listings/${x.id}/buy/`, { method: "POST", body: { total: x.buyer_total } }); toast("ok", "Sotib olindi! Sotuvchi NFT'ni o'tkazadi."); }
    catch (e) { toast("err", marketErr(e)); }
    finally { setBusy(false); setPick(null); s.reload(); }
  }
  if (s.loading && !s.data) return <Skeleton className="h-44" />;
  if (s.error || !s.data) return <Note>{marketErr(s.error)} <button className="underline" onClick={s.reload}>Qayta urinish</button></Note>;
  if (!s.data.items.length) return <Note>Hozircha sotuvda NFT yo&apos;q.</Note>;
  return (
    <>
      <NftGrid>
        {s.data.items.map((x) => (
          <NftCard key={x.id} nft={x} badge={x.role === "seller" ? "Sizniki" : undefined}>
            <p className="text-[13.5px] font-bold text-sky-200">{uzs(x.buyer_total)}</p>
            {x.role !== "seller" && <button className="btn-ice mt-auto" onClick={() => setPick(x)}>Sotib olish</button>}
          </NftCard>
        ))}
      </NftGrid>
      {pick && (
        <Sheet title={`${pick.title} #${pick.number}`} onClose={() => !busy && setPick(null)}>
          <p className="text-2xl font-bold text-sky-200">{uzs(pick.buyer_total)}</p>
          <div className="frost space-y-1 rounded-xl p-3 text-[13px]">
            <p className="flex justify-between gap-2"><span className="text-white/60">NFT narxi</span><span>{uzs(pick.price)}</span></p>
            <p className="flex justify-between gap-2"><span className="text-white/60">Bozor komissiyasi ({pick.fee_percent}%)</span><span>{pick.fee_payer === "buyer" ? uzs(pick.buyer_total - pick.price - (pick.transfer_payer === "buyer" ? pick.transfer_cost : 0)) : "sotuvchi to'laydi"}</span></p>
            {pick.transfer_stars > 0 && <p className="flex justify-between gap-2"><span className="text-white/60">O&apos;tkazish ({pick.transfer_stars} Stars)</span><span>{pick.transfer_payer === "buyer" ? uzs(pick.transfer_cost) : "sotuvchi to'laydi"}</span></p>}
          </div>
          {!profile?.tg_username ? <p className="text-sm text-amber-300">NFT olish uchun Telegram sozlamalarida username o&apos;rnating, keyin Mini App&apos;ni qayta oching.</p> : (<>
            <p className="text-[13px] text-sky-100/70">NFT <b>@{profile.tg_username}</b> ga o&apos;tkaziladi. Pul balansingizdan yechiladi va NFT sizga yetib borguncha himoyada turadi.</p>
            <button className="btn-ice w-full" disabled={busy} onClick={() => buy(pick)}>{busy ? "…" : "Tasdiqlab sotib olish"}</button>
          </>)}
          <a href="/wallet" className="block text-center text-[13px] underline text-sky-200">Balansni to&apos;ldirish</a>
        </Sheet>
      )}
    </>
  );
}

function Deals() {
  const toast = useToast();
  const s = useAsync(() => api<Listing[]>("/api/market/deals/"));
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState<Listing | null>(null);
  async function act(x: Listing, a: "confirm" | "verify") {
    setBusy(true);
    try { await api(`/api/market/listings/${x.id}/${a}/`, { method: "POST" }); toast("ok", "Bitim yakunlandi"); }
    catch (e) { toast("err", marketErr(e)); }
    finally { setBusy(false); setSure(null); s.reload(); }
  }
  if (s.loading && !s.data) return <Skeleton className="h-44" />;
  if (s.error || !s.data) return <Note>{marketErr(s.error)} <button className="underline" onClick={s.reload}>Qayta urinish</button></Note>;
  if (!s.data.length) return <Note>Bitimlar yo&apos;q.</Note>;
  return (
    <>
      <NftGrid>
        {s.data.map((x) => (
          <NftCard key={x.id} nft={x} badge={STATUS_LABEL[x.status]}>
            <p className="text-[12.5px] text-sky-100/70">{x.role === "seller" ? "Sotdingiz" : "Oldingiz"}: <b className="text-sky-200">{uzs(x.role === "seller" ? x.seller_amount ?? 0 : x.buyer_total)}</b></p>
            {x.status === "awaiting_transfer" && (x.role === "seller" ? (<>
              <p className="text-[12px] text-amber-200">NFT&apos;ni <b>@{x.buyer_username}</b> ga o&apos;tkazing</p>
              <button className="btn-ice mt-auto" disabled={busy} onClick={() => act(x, "verify")}>Tekshirish</button>
            </>) : <button className="btn-ice mt-auto" disabled={busy} onClick={() => setSure(x)}>Qabul qildim</button>)}
          </NftCard>
        ))}
      </NftGrid>
      {sure && (
        <Sheet title="NFT sizga yetib keldimi?" onClose={() => !busy && setSure(null)}>
          <p className="text-sm text-sky-100/75">Tasdiqlasangiz, pul sotuvchiga o&apos;tadi va <b>qaytarib bo&apos;lmaydi</b>. Faqat {sure.title} #{sure.number} profilingizga kelganini ko&apos;rgach bosing.</p>
          <div className="flex gap-2"><button className="btn-ghost flex-1" onClick={() => setSure(null)}>Yo&apos;q</button>
            <button className="btn-ice flex-1" disabled={busy} onClick={() => act(sure, "confirm")}>Ha, oldim</button></div>
        </Sheet>
      )}
    </>
  );
}

function Money() {
  const toast = useToast();
  const s = useAsync(() => api<Withdrawals>("/api/market/withdrawals/"));
  const [amount, setAmount] = useState("");
  const [card, setCard] = useState("");
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState("");
  useEffect(() => { setKey(Math.random().toString(36).slice(2) + Date.now().toString(36)); }, [amount, card]);
  const n = parseAmount(amount);
  async function send() {
    setBusy(true);
    try {
      await api("/api/market/withdrawals/", { method: "POST", body: { amount: n, card_number: card, idempotency_key: key } });
      toast("ok", "So'rov adminga yuborildi"); setAmount(""); s.reload();
    } catch (e) { toast("err", marketErr(e)); } finally { setBusy(false); }
  }
  if (s.loading && !s.data) return <Skeleton className="h-44" />;
  if (s.error || !s.data) return <Note>{marketErr(s.error)} <button className="underline" onClick={s.reload}>Qayta urinish</button></Note>;
  const label = { pending: "Kutilmoqda", paid: "To'landi", rejected: "Rad etildi" };
  return (
    <div className="space-y-3">
      <div className="frost rounded-2xl p-4"><p className="text-[12px] text-sky-100/60">Yechib olish mumkin (NFT sotuvidan)</p>
        <p className="text-[26px] font-bold text-sky-200">{uzs(s.data.withdrawable)}</p>
        {!!s.data.min && <p className="text-[12px] text-sky-100/50">Minimal: {uzs(s.data.min)}</p>}</div>
      {s.data.withdrawable > 0 && (
        <div className="frost space-y-2.5 rounded-2xl p-4">
          <input className="input" inputMode="numeric" placeholder="Summa (so'm)" value={amount} onChange={(e) => setAmount(e.target.value)} />
          <input className="input" inputMode="numeric" placeholder="Karta raqami (16 ta raqam)" value={card} maxLength={19} onChange={(e) => setCard(e.target.value)} />
          <button className="btn-ice w-full" disabled={busy || !n || card.replace(/\s/g, "").length !== 16} onClick={send}>{busy ? "…" : "Pulni yechish"}</button>
        </div>
      )}
      {s.data.items.map((w) => (
        <div key={w.id} className="frost flex items-center justify-between gap-2 rounded-2xl px-4 py-3 text-sm">
          <span>{uzs(w.amount)} <span className="text-sky-100/50">· ****{w.card_last4}</span></span><span className="text-[12px] text-sky-200">{label[w.status]}</span>
        </div>
      ))}
    </div>
  );
}

export default function MarketPage() {
  const [tab, setTab] = useState<Tab>("shop");
  return (
    <Winter>
      <PageTitle back="/profile" sub="Qishki NFT bozori">NFT bozor</PageTitle>
      <div className="grid grid-cols-4 gap-1 rounded-2xl bg-black/25 p-1">
        {TABS.map(([v, l]) => <button key={v} onClick={() => setTab(v)} className={`rounded-xl px-1 py-2 text-[12px] font-semibold ${tab === v ? "bg-sky-300 text-slate-900" : "text-sky-100/65"}`}>{l}</button>)}
      </div>
      {tab === "shop" ? <Shop /> : tab === "mine" ? <MyNfts /> : tab === "deals" ? <Deals /> : <Money />}
    </Winter>
  );
}

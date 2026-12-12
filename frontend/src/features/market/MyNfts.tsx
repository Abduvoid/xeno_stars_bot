"use client";
import { useState } from "react";
import { Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { parseAmount, uzs } from "@/services/format";
import { STATUS_LABEL, type MyNfts as Data } from "./types";
import { marketErr, NftCard, NftGrid, Sheet } from "./ui";

/** NFTs on the user's Telegram profile. Selling is optional: each card just offers it. */
export function MyNfts() {
  const toast = useToast();
  const s = useAsync(() => api<Data>("/api/market/my-nfts/"));
  const [pick, setPick] = useState<Data["nfts"][number] | null>(null);
  const [price, setPrice] = useState("");
  const [payer, setPayer] = useState<"seller" | "buyer">("seller");
  const [mover, setMover] = useState<"seller" | "buyer">("seller");
  const [busy, setBusy] = useState(false);

  const n = parseAmount(price);
  const pct = s.data?.fee_percent ?? null;
  const fee = n && pct !== null ? Math.floor((n * pct) / 100) : 0;
  const stars = s.data?.transfer_stars ?? 0;
  const extra = mover === "buyer" ? s.data?.transfer_cost ?? 0 : 0;
  const choose = (value: "seller" | "buyer", set: (v: "seller" | "buyer") => void) => (
    <div className="grid grid-cols-2 gap-2">
      {([["seller", "O'zimdan"], ["buyer", "Xaridordan"]] as const).map(([v, l]) => (
        <button key={v} onClick={() => set(v)} className={`rounded-xl border px-3 py-2.5 text-sm ${value === v ? "border-sky-300 bg-sky-300/20 font-semibold" : "border-white/10 bg-white/5 text-white/60"}`}>{l}</button>
      ))}
    </div>
  );

  async function act(path: string, body: unknown, done: string) {
    setBusy(true);
    try { await api(path, { method: "POST", body }); toast("ok", done); setPick(null); setPrice(""); await s.reload(); }
    catch (e) { toast("err", marketErr(e)); } finally { setBusy(false); }
  }

  if (s.loading && !s.data) return <Skeleton className="h-44" />;
  if (s.error || !s.data) return <p className="frost rounded-2xl p-4 text-center text-[13px]">{marketErr(s.error)} <button className="underline" onClick={s.reload}>Qayta urinish</button></p>;
  if (!s.data.nfts.length) return <p className="frost rounded-2xl p-4 text-center text-[13px] text-sky-100/70">Profilingizda hozircha NFT ko&apos;rinmayapti. Telegram profilida ko&apos;rsatilgan NFT sovg&apos;alar shu yerda chiqadi.</p>;

  return (
    <>
      <NftGrid>
        {s.data.nfts.map((x) => (
          <NftCard key={x.name} nft={x} badge={x.listing ? STATUS_LABEL[x.listing.status] : undefined}>
            {x.listing ? (<>
              <p className="text-[13px] font-bold text-sky-200">{uzs(x.listing.price)}</p>
              {x.listing.status === "active" && <button className="btn-ghost mt-auto !py-2 text-[12.5px]" disabled={busy}
                onClick={() => act(`/api/market/listings/${x.listing!.id}/cancel/`, undefined, "Sotuvdan olindi")}>Sotuvdan olish</button>}
            </>) : <button className="btn-ice mt-auto" onClick={() => { setPick(x); setPrice(""); setPayer("seller"); setMover("seller"); }}>Sotuvga qo&apos;yish</button>}
          </NftCard>
        ))}
      </NftGrid>

      {pick && (
        <Sheet title={`${pick.title} #${pick.number}`} onClose={() => !busy && setPick(null)}>
          {pct === null ? <p className="text-sm text-amber-300">Komissiya hali belgilanmagan, sotuvga qo&apos;yib bo&apos;lmaydi.</p> : (<>
            <label className="block space-y-1 text-sm"><span className="text-sky-100/70">Narxingiz (so&apos;m)</span>
              <input className="input" inputMode="numeric" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="100000" /></label>
            <p className="text-sm text-sky-100/70">Bozor komissiyasi <b>{pct}%</b>: kim to&apos;laydi?</p>
            {choose(payer, setPayer)}
            {stars > 0 && (<>
              <p className="text-sm text-sky-100/70">NFT o&apos;tkazish uchun Telegram <b>{stars} Stars</b> oladi ({uzs(s.data.transfer_cost)}): kim to&apos;laydi?</p>
              {choose(mover, setMover)}
            </>)}
            {!!n && <div className="frost space-y-1 rounded-xl p-3 text-sm">
              <p className="flex justify-between gap-2"><span className="text-white/60">Xaridor to&apos;laydi</span><b>{uzs((payer === "buyer" ? n + fee : n) + extra)}</b></p>
              <p className="flex justify-between gap-2"><span className="text-white/60">Sizga tushadi</span><b className="text-emerald-300">{uzs((payer === "seller" ? n - fee : n) + extra)}</b></p>
              <p className="flex justify-between gap-2 text-[12px] text-white/45"><span>Bozor komissiyasi ({pct}%)</span><span>{uzs(fee)}</span></p>
              {stars > 0 && <p className="text-[12px] text-white/45">{mover === "seller" ? `${stars} Stars ni NFT o'tkazayotganda o'zingiz to'laysiz.` : `${stars} Stars puli xaridordan olinib, sizga qo'shiladi.`}</p>}
            </div>}
            <button className="btn-ice w-full" disabled={busy || !n} onClick={() => act("/api/market/listings/", { gift_name: pick.name, price: n, fee_payer: payer, transfer_payer: mover }, "Sotuvga qo'yildi")}>{busy ? "…" : "Sotuvga qo'yish"}</button>
          </>)}
        </Sheet>
      )}
    </>
  );
}

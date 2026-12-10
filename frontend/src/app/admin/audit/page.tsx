"use client";
import { useState } from "react";
import { adminErr, Chips, MoreButton, SuperOnly, usePaged } from "@/components/admin";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { dateTime } from "@/services/format";
import type { AuditEntry } from "@/types";

type F = "" | "deposit." | "order." | "wallet." | "user." | "settings." | "card." | "supplier.";
const FILTERS: [F, string][] = [["", "Hammasi"], ["deposit.", "Depozit"], ["order.", "Buyurtma"], ["wallet.", "Balans"], ["user.", "Foydalanuvchi"],
  ["settings.", "Narx"], ["card.", "Karta"], ["supplier.", "Supplier"]];

export default function AdminAudit() {
  const [f, setF] = useState<F>("");
  const list = usePaged<AuditEntry>(`/api/admin/audit-log/?action=${f}`, 50);
  return (
    <SuperOnly>
      <div className="space-y-3">
        <Chips value={f} options={FILTERS} onChange={setF} />
        {list.error ? <ErrorState text={adminErr(list.error)} onRetry={list.reload} />
          : list.loading && !list.items.length ? <Skeleton className="h-32" />
          : !list.items.length ? <EmptyState title="Yozuvlar yo'q" />
          : <div className="glass divide-y divide-white/5">{list.items.map((a) => (
              <div key={a.id} className="space-y-0.5 px-4 py-2.5 text-sm">
                <div className="flex justify-between gap-2"><span className="font-mono text-xs text-electric-400">{a.action}</span><span className="text-xs text-white/45">{dateTime(a.created_at)}</span></div>
                <p className="text-xs">{a.actor}{a.target_type ? ` → ${a.target_type} #${a.target_id}` : ""}</p>
                {Object.keys(a.metadata).length > 0 && <p className="break-all font-mono text-[11px] text-white/45">{JSON.stringify(a.metadata)}</p>}
              </div>))}</div>}
        <MoreButton shown={list.items.length} count={list.count} loading={list.loading} onMore={list.more} />
      </div>
    </SuperOnly>
  );
}

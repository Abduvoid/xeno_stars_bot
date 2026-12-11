"use client";
import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { adminErr, Chips, MoreButton, SearchBox, usePaged, who } from "@/components/admin";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { uzs } from "@/services/format";
import type { AdminUser } from "@/types";

type Role = "" | "staff" | "blocked";
const ROLES: [Role, string][] = [["", "Hammasi"], ["staff", "Adminlar"], ["blocked", "Bloklangan"]];

export default function AdminUsers() {
  const [role, setRole] = useState<Role>("");
  const [q, setQ] = useState("");
  const list = usePaged<AdminUser>(`/api/admin/users/?role=${role}&q=${encodeURIComponent(q)}`);
  return (
    <div className="space-y-3">
      <Chips value={role} options={ROLES} onChange={setRole} />
      <SearchBox onSearch={setQ} placeholder="@username, ism, telefon yoki Telegram ID" />
      {list.error ? <ErrorState text={adminErr(list.error)} onRetry={list.reload} />
        : list.loading && !list.items.length ? <Skeleton className="h-32" />
        : !list.items.length ? <EmptyState title="Foydalanuvchi topilmadi" />
        : <div className="glass divide-y divide-white/5">
            {list.items.map((u) => (
              <Link key={u.id} href={`/admin/users/${u.id}`} className="flex items-center gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{u.first_name || who(u)}
                    {u.is_superuser ? <span className="ml-2 text-xs text-gold-300">bosh admin</span> : u.is_staff ? <span className="ml-2 text-xs text-electric-400">admin</span> : null}
                    {u.is_blocked && <span className="ml-2 text-xs text-rose-300">bloklangan</span>}</p>
                  <p className="text-xs text-white/50">{who(u)}{u.phone ? ` · ${u.phone}` : ""} · {u.orders_count} buyurtma · sarflagan {uzs(u.spent)}</p>
                </div>
                <span className="text-sm">{uzs(u.balance)}</span>
                <ChevronRight className="h-4 w-4 text-white/30" />
              </Link>
            ))}
          </div>}
      <MoreButton shown={list.items.length} count={list.count} loading={list.loading} onMore={list.more} />
    </div>
  );
}

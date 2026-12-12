"use client";
import { AnimatePresence, motion } from "framer-motion";
import { Search, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError, ERR_UZ } from "@/services/api";
import type { AdminOrder, Paged } from "@/types";

/** Admin screens show the server's own message when there is no Uzbek text for a code. */
export const adminErr = (e: unknown) =>
  e instanceof ApiError ? (ERR_UZ[e.code] ?? e.message) : "Xatolik yuz berdi.";

const TABS: { href: string; label: string; superOnly?: boolean }[] = [
  { href: "/admin", label: "Statistika" }, { href: "/admin/deposits", label: "Depozitlar" },
  { href: "/admin/orders", label: "Buyurtmalar" }, { href: "/admin/market", label: "NFT bozor", superOnly: true }, { href: "/admin/users", label: "Foydalanuvchilar" },
  { href: "/admin/prices", label: "Narxlar", superOnly: true }, { href: "/admin/cards", label: "Kartalar", superOnly: true },
  { href: "/admin/suppliers", label: "Supplierlar", superOnly: true }, { href: "/admin/audit", label: "Audit", superOnly: true },
];

export function AdminTabs() {
  const path = usePathname();
  const { profile } = useAuth();
  return (
    <nav className="-mx-4 mb-4 overflow-x-auto px-4">
      <ul className="flex w-max gap-2">
        {TABS.filter((t) => !t.superOnly || profile?.is_superuser).map((t) => {
          const active = t.href === "/admin" ? path === "/admin" : path.startsWith(t.href);
          return (
            <li key={t.href}>
              <Link href={t.href} className={`block whitespace-nowrap rounded-full px-3.5 py-1.5 text-sm transition ${active ? "bg-electric-600 text-white shadow-glow" : "bg-white/5 text-white/65"}`}>{t.label}</Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function Forbidden({ text = "Bu bo'lim faqat adminlar uchun." }: { text?: string }) {
  return (
    <div className="glass mt-10 flex flex-col items-center gap-3 px-6 py-10 text-center">
      <ShieldAlert className="h-10 w-10 text-rose-400" /><p>{text}</p>
      <Link href="/" className="btn-ghost">Bosh sahifa</Link>
    </div>
  );
}

/** Renders children only for the superadmin; the server enforces the same rule. */
export function SuperOnly({ children }: { children: ReactNode }) {
  const { profile } = useAuth();
  return profile?.is_superuser ? <>{children}</> : <Forbidden text="Bu bo'lim faqat bosh admin uchun." />;
}

export function Chips<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="-mx-4 overflow-x-auto px-4"><div className="flex w-max gap-1.5">
      {options.map(([v, l]) => (
        <button key={v} onClick={() => onChange(v)} className={`rounded-lg px-3 py-1.5 text-xs transition ${v === value ? "bg-gold-400/20 text-gold-300" : "bg-white/5 text-white/60"}`}>{l}</button>
      ))}
    </div></div>
  );
}

export function SearchBox({ onSearch, placeholder = "Qidirish: @username, Telegram ID…" }: { onSearch: (q: string) => void; placeholder?: string }) {
  const [v, setV] = useState("");
  useEffect(() => { const t = setTimeout(() => onSearch(v.trim()), 350); return () => clearTimeout(t); }, [v, onSearch]);
  return (
    <label className="relative block">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-white/40" />
      <input className="input !py-2.5 pl-9 text-sm" value={v} onChange={(e) => setV(e.target.value)} placeholder={placeholder} />
    </label>
  );
}

export function Stat({ label, value, hint, tone = "default", href }: { label: string; value: ReactNode; hint?: string; tone?: "default" | "gold" | "warn"; href?: string }) {
  const body = (
    <div className={`glass h-full p-4 ${tone === "warn" ? "border-amber-400/30" : ""}`}>
      <p className="text-xs text-white/55">{label}</p>
      <p className={`mt-1 text-xl font-semibold ${tone === "gold" ? "gold-text" : tone === "warn" ? "text-amber-300" : ""}`}>{value}</p>
      {hint && <p className="mt-0.5 text-[11px] text-white/40">{hint}</p>}
    </div>
  );
  return href ? <Link href={href} className="block">{body}</Link> : body;
}

/** Paged list against a `{count, results}` admin endpoint. Changing `path` restarts from the first page. */
export function usePaged<T>(path: string, limit = 30) {
  const [items, setItems] = useState<T[]>([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const sep = path.includes("?") ? "&" : "?";
  const load = useCallback(async (offset: number) => {
    setLoading(true); setError(null);
    try {
      const r = await api<Paged<T>>(`${path}${sep}limit=${limit}&offset=${offset}`);
      setCount(r.count); setItems((prev) => (offset === 0 ? r.results : [...prev, ...r.results]));
    } catch (e) { setError(e); } finally { setLoading(false); }
  }, [path, sep, limit]);
  useEffect(() => { setItems([]); load(0); }, [load]);
  const replace = useCallback((pred: (x: T) => boolean, next: T) => setItems((s) => s.map((x) => (pred(x) ? next : x))), []);
  return { items, count, loading, error, reload: () => load(0), more: () => load(items.length), hasMore: items.length < count, replace };
}

export function MoreButton({ shown, count, loading, onMore }: { shown: number; count: number; loading: boolean; onMore: () => void }) {
  if (shown >= count) return count ? <p className="py-2 text-center text-xs text-white/40">Jami: {count}</p> : null;
  return <button className="btn-ghost w-full text-sm" disabled={loading} onClick={onMore}>Ko&apos;proq ({shown}/{count})</button>;
}

type DialogField = { name: string; label: string; type?: "text" | "number"; placeholder?: string; required?: boolean };
export type DialogSpec = { title: string; text?: string; fields?: DialogField[]; confirm: string; danger?: boolean; run: (values: Record<string, string>) => Promise<void> };

/** Confirmation sheet. window.prompt/confirm are unreliable inside Telegram, so every admin action uses this. */
export function ActionDialog({ spec, onClose }: { spec: DialogSpec | null; onClose: () => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setValues({}); setErr(""); setBusy(false); }, [spec]);
  const missing = spec?.fields?.some((f) => f.required && !values[f.name]?.trim());
  if (typeof document === "undefined") return null;
  return createPortal(
    <AnimatePresence>
      {spec && (
        <motion.div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 backdrop-blur-sm sm:items-center" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => !busy && onClose()}>
          <motion.div className="glass w-full max-w-md space-y-3 rounded-b-none bg-navy-900/95 p-5 sm:rounded-2xl" style={{ paddingBottom: "max(1.25rem, env(safe-area-inset-bottom))" }}
            initial={{ y: 40 }} animate={{ y: 0 }} exit={{ y: 40 }} onClick={(e) => e.stopPropagation()}>
            <p className="font-display text-lg font-bold">{spec.title}</p>
            {spec.text && <p className="text-sm text-white/70">{spec.text}</p>}
            {spec.fields?.map((f) => (
              <label key={f.name} className="block space-y-1 text-sm"><span className="text-white/60">{f.label}</span>
                <input className="input" inputMode={f.type === "number" ? "numeric" : undefined} placeholder={f.placeholder}
                  value={values[f.name] ?? ""} onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))} /></label>
            ))}
            {err && <p className="rounded-lg bg-rose-500/10 p-2 text-sm text-rose-300">{err}</p>}
            <div className="flex gap-2 pt-1">
              <button className="btn-ghost flex-1" disabled={busy} onClick={onClose}>Bekor</button>
              <button className={`flex-1 ${spec.danger ? "btn-ghost !border-rose-400/40 !bg-rose-500/20 text-rose-200" : "btn-primary"}`} disabled={busy || missing}
                onClick={async () => {
                  setBusy(true); setErr("");
                  try { await spec.run(values); onClose(); } catch (e) { setErr(adminErr(e)); setBusy(false); }
                }}>{busy ? "…" : spec.confirm}</button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export const who = (u: { tg_username: string; telegram_id: number | null }) => (u.tg_username ? `@${u.tg_username}` : `ID ${u.telegram_id ?? "—"}`);

export const orderTitle = (o: Pick<AdminOrder, "kind" | "quantity" | "months" | "gift_name">) =>
  o.kind === "stars" ? `${o.quantity} Stars` : o.kind === "premium" ? `Premium ${o.months} oy` : o.gift_name ?? "Gift";

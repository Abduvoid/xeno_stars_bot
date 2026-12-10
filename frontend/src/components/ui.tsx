"use client";
import { AlertTriangle, Check, ChevronLeft, Copy, Inbox } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { useState } from "react";
import { Logo, StarArt } from "@/components/Art";
import { useToast } from "@/hooks/useToast";

export { Logo };

export function StarLoader({ label = "Yuklanmoqda…" }: { label?: string }) {
  return (
    <div className="flex min-h-[70vh] flex-col items-center justify-center gap-5">
      <div className="relative flex h-24 w-24 items-center justify-center">
        <div className="spin-slow absolute inset-0 rounded-full border-2 border-white/[.06] border-t-gold-400" />
        <StarArt size={52} className="float" />
      </div>
      <div className="text-center"><p className="font-display text-[17px] font-extrabold tracking-tight">XENO<span className="gold-text">STARS</span></p><p className="mt-1.5 text-[13px] text-white/45">{label}</p></div>
    </div>
  );
}

export const Skeleton = ({ className = "h-20" }: { className?: string }) => <div className={`skeleton rounded-[22px] ${className}`} />;

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-2 px-6 py-10 text-center">
      <div className="mb-1 flex h-14 w-14 items-center justify-center rounded-2xl bg-white/[.05]"><Inbox className="h-7 w-7 text-white/40" /></div>
      <p className="font-semibold">{title}</p>
      {hint && <p className="text-[13px] text-white/50">{hint}</p>}{action}
    </div>
  );
}

export function ErrorState({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return (
    <div className="card flex flex-col items-center gap-3 px-6 py-8 text-center">
      <AlertTriangle className="h-8 w-8 text-rose-400" /><p className="text-sm text-white/80">{text}</p>
      {onRetry && <button className="btn-ghost !py-2.5 text-sm" onClick={onRetry}>Qayta urinish</button>}
    </div>
  );
}

export function CopyButton({ value, label = "Nusxalash" }: { value: string; label?: string }) {
  const [done, setDone] = useState(false);
  const toast = useToast();
  return (
    <button className="btn-ghost !px-3 !py-2 text-sm" onClick={async () => {
      try { await navigator.clipboard.writeText(value); setDone(true); toast("ok", "Nusxalandi"); setTimeout(() => setDone(false), 1500); }
      catch { toast("err", "Nusxalab bo'lmadi"); }
    }}>
      {done ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}{label}
    </button>
  );
}

const BADGE: Record<string, [string, string]> = {
  pending: ["Kutilmoqda", "bg-amber-400/10 text-amber-300"], under_review: ["Tekshirilmoqda", "bg-sky-400/10 text-sky-300"],
  approved: ["Tasdiqlandi", "bg-emerald-400/10 text-emerald-300"], rejected: ["Rad etildi", "bg-rose-400/10 text-rose-300"],
  cancelled: ["Bekor qilindi", "bg-white/[.06] text-white/50"], expired: ["Muddati tugagan", "bg-white/[.06] text-white/50"],
  processing: ["Jarayonda", "bg-sky-400/10 text-sky-300"], manual_processing: ["Bajarilmoqda", "bg-amber-400/10 text-amber-300"],
  completed: ["Muvaffaqiyatli", "bg-emerald-400/10 text-emerald-300"], failed: ["Qaytarildi", "bg-rose-400/10 text-rose-300"],
};
export const StatusBadge = ({ status }: { status: string }) => {
  const [t, c] = BADGE[status] ?? [status, "bg-white/10"];
  return <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold ${c}`}>{t}</span>;
};

/** Compact page header; `back` shows an in-app back link (Telegram's own BackButton is shown too). */
export const PageTitle = ({ children, sub, back, icon }: { children: ReactNode; sub?: string; back?: string; icon?: ReactNode }) => (
  <div className="enter mb-4 flex items-center gap-3">
    {back && <Link href={back} className="press flex h-9 w-9 items-center justify-center rounded-full bg-white/[.06]"><ChevronLeft className="h-5 w-5" /></Link>}
    {icon}
    <div className="min-w-0"><h1 className="truncate font-display text-[20px] font-bold leading-tight">{children}</h1>{sub && <p className="mt-0.5 text-[13px] text-white/50">{sub}</p>}</div>
  </div>
);

/** Telegram photo, or a gradient letter avatar. */
export function Avatar({ src, name, size = 40 }: { src?: string | null; name?: string; size?: number }) {
  const [broken, setBroken] = useState(false);
  const letter = (name || "X").trim().charAt(0).toUpperCase() || "X";
  if (src && !broken)
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" width={size} height={size} onError={() => setBroken(true)} className="shrink-0 rounded-full object-cover ring-2 ring-white/10" style={{ width: size, height: size }} />;
  return (
    <div className="flex shrink-0 items-center justify-center rounded-full font-display font-bold text-white ring-2 ring-white/10"
      style={{ width: size, height: size, fontSize: size * .42, background: "linear-gradient(135deg,#A78BFA,#7C3AED)" }}>{letter}</div>
  );
}

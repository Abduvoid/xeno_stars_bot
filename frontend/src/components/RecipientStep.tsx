"use client";
import { CheckCircle2, Search, ShieldAlert, X } from "lucide-react";
import { useRef, useState } from "react";
import { useToast } from "@/hooks/useToast";
import { api, errText } from "@/services/api";
import type { Recipient } from "@/types";

export type Confirmed = { username: string; unverified: boolean };

function AvatarPlaceholder({ username, photoUrl }: { username: string; photoUrl?: string | null }) {
  if (photoUrl) {
    return <img src={photoUrl} alt="" className="h-11 w-11 rounded-full object-cover ring-2 ring-gold-400/40" />;
  }
  const letter = username[0]?.toUpperCase() ?? "?";
  const colors = ["bg-blue-500", "bg-purple-500", "bg-emerald-500", "bg-rose-500", "bg-gold-500", "bg-sky-500"];
  const color = colors[username.charCodeAt(0) % colors.length];
  return (
    <span className={`flex h-11 w-11 items-center justify-center rounded-full ${color} text-lg font-bold text-white`}>
      {letter}
    </span>
  );
}

export function RecipientStep({ onConfirm, onReset }: { onConfirm: (r: Confirmed) => void; onReset?: () => void }) {
  const toast = useToast();
  const [value, setValue] = useState("");
  const [rec, setRec] = useState<Recipient | null>(null);
  const [busy, setBusy] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const clean = value.replace(/^@/, "").trim();
  const canSearch = clean.length >= 5 && !busy;

  async function check(u = clean) {
    if (u.length < 5) return;
    setBusy(true); setRec(null); setAgreed(false); onReset?.();
    try {
      const r = await api<Recipient>("/api/recipients/resolve/", { method: "POST", body: { username: u } });
      setRec(r);
      if (r.state === "verified") onConfirm({ username: r.username, unverified: false });
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  }

  function reset() {
    setValue(""); setRec(null); setAgreed(false); onReset?.();
    setTimeout(() => inputRef.current?.focus(), 50);
  }

  /* ── verified card ── */
  if (rec?.state === "verified") {
    return (
      <div className="glass flex items-center gap-3 p-4">
        <AvatarPlaceholder username={rec.username} photoUrl={rec.photo_url} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold">{rec.display_name || rec.username}</p>
          <p className="text-xs text-white/50">@{rec.username}</p>
        </div>
        <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-400" />
        <button onClick={reset} className="shrink-0 rounded-full p-1 text-white/40 hover:text-white/80 transition">
          <X className="h-4 w-4" />
        </button>
      </div>
    );
  }

  /* ── unverified card ── */
  if (rec?.state === "unverified") {
    return (
      <div className="glass space-y-3 p-4">
        <div className="flex items-center gap-3">
          <AvatarPlaceholder username={rec.username} photoUrl={null} />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">@{rec.username}</p>
            <p className="text-xs text-white/50">{agreed ? "Tasdiqlandi" : "Username to'g'rimi?"}</p>
          </div>
          <button onClick={reset} className="shrink-0 rounded-full p-1 text-white/40 hover:text-white/80 transition">
            <X className="h-4 w-4" />
          </button>
        </div>
        {!agreed && <button className="btn-primary w-full" onClick={() => { setAgreed(true); onConfirm({ username: rec.username, unverified: true }); }}>
          Ha, davom etish
        </button>}
      </div>
    );
  }

  /* ── input ── */
  return (
    <div className="glass space-y-3 p-5">
      <label className="text-sm text-white/60">Qabul qiluvchi username</label>
      <div className="flex items-stretch gap-2">
        <div className="relative flex flex-1 items-center">
          <span className="pointer-events-none absolute left-3 select-none text-sm text-white/40">@</span>
          <input
            ref={inputRef}
            className="input pl-7 pr-8"
            placeholder="username"
            autoCapitalize="none"
            autoCorrect="off"
            value={value}
            onChange={(e) => { setValue(e.target.value); setRec(null); onReset?.(); }}
            onKeyDown={(e) => { if (e.key === "Enter" && canSearch) { e.preventDefault(); check(); } }}
          />
          {value && !busy && (
            <button onClick={reset} className="absolute right-2 rounded-full p-1 text-white/40 hover:text-white/80 transition">
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Search button — only triggers on explicit press or Enter */}
        <button
          onClick={() => check()}
          disabled={!canSearch}
          aria-label="Qidirish"
          className="btn-primary flex shrink-0 items-center justify-center px-4 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy
            ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
            : <Search className="h-4 w-4" />
          }
        </button>
      </div>

      {/* Skeleton while loading */}
      {busy && (
        <div className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
          <span className="h-11 w-11 animate-pulse rounded-full bg-white/10" />
          <div className="space-y-2">
            <span className="block h-3 w-32 animate-pulse rounded bg-white/10" />
            <span className="block h-2 w-20 animate-pulse rounded bg-white/10" />
          </div>
        </div>
      )}

      {rec?.state === "invalid" && (
        <p className="flex items-center gap-2 text-sm text-rose-300">
          <ShieldAlert className="h-4 w-4 shrink-0" />{rec.message}
        </p>
      )}
    </div>
  );
}

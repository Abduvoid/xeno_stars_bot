"use client";
import { CheckCircle2, Search, ShieldAlert, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useToast } from "@/hooks/useToast";
import { api, errText } from "@/services/api";
import type { Recipient } from "@/types";

export type Confirmed = { username: string; unverified: boolean };

function AvatarImg({ username, photoUrl, size = 44 }: { username: string; photoUrl?: string | null; size?: number }) {
  if (photoUrl) {
    return (
      <img
        src={photoUrl}
        alt=""
        style={{ width: size, height: size }}
        className="rounded-full object-cover ring-2 ring-gold-400/40 shrink-0"
      />
    );
  }
  const letter = username[0]?.toUpperCase() ?? "?";
  const colors = ["bg-blue-500", "bg-purple-500", "bg-emerald-500", "bg-rose-500", "bg-gold-500", "bg-sky-500"];
  const color = colors[username.charCodeAt(0) % colors.length];
  return (
    <span
      style={{ width: size, height: size, fontSize: size * 0.4 }}
      className={`flex items-center justify-center rounded-full ${color} font-bold text-white shrink-0`}
    >
      {letter}
    </span>
  );
}

export function RecipientStep({ onConfirm, onReset }: { onConfirm: (r: Confirmed) => void; onReset?: () => void }) {
  const toast = useToast();
  const [value, setValue]           = useState("");
  const [rec, setRec]               = useState<Recipient | null>(null);
  const [busy, setBusy]             = useState(false);
  const [agreed, setAgreed]         = useState(false);
  /* typing preview (photo only, no verification) */
  const [preview, setPreview]       = useState<{ name: string; photo: string } | null>(null);
  const previewSeq                  = useRef(0);
  const inputRef                    = useRef<HTMLInputElement>(null);

  const clean      = value.replace(/^@/, "").trim();
  const canSearch  = clean.length >= 5 && !busy;

  /* ── photo preview while typing ── */
  useEffect(() => {
    setPreview(null);
    if (clean.length < 5 || rec) return;
    const seq = ++previewSeq.current;
    const timer = setTimeout(async () => {
      try {
        const r = await api<{ display_name: string; photo_url: string | null }>(
          `/api/public/avatar-lookup/?username=${encodeURIComponent(clean)}`,
          { auth: false }
        );
        if (previewSeq.current === seq && r.photo_url) {
          setPreview({ name: r.display_name || clean, photo: r.photo_url });
        }
      } catch { /* silent */ }
    }, 500);
    return () => clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clean, rec]);

  async function check(u = clean) {
    if (u.length < 5) return;
    previewSeq.current++;   // cancel any in-flight preview
    setPreview(null);
    setBusy(true); setRec(null); setAgreed(false); onReset?.();
    try {
      const r = await api<Recipient>("/api/recipients/resolve/", { method: "POST", body: { username: u } });
      setRec(r);
      if (r.state === "verified") onConfirm({ username: r.username, unverified: false });
    } catch (e) { toast("err", errText(e)); } finally { setBusy(false); }
  }

  function reset() {
    setValue(""); setRec(null); setAgreed(false); setPreview(null);
    previewSeq.current++;
    onReset?.();
    setTimeout(() => inputRef.current?.focus(), 50);
  }

  /* ── verified card ── */
  if (rec?.state === "verified") {
    return (
      <div className="glass flex items-center gap-3 p-4">
        <AvatarImg username={rec.username} photoUrl={rec.photo_url} size={44} />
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
          <AvatarImg username={rec.username} photoUrl={null} size={44} />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">@{rec.username}</p>
            <p className="text-xs text-white/50">{agreed ? "Tasdiqlandi" : "Username to'g'rimi?"}</p>
          </div>
          <button onClick={reset} className="shrink-0 rounded-full p-1 text-white/40 hover:text-white/80 transition">
            <X className="h-4 w-4" />
          </button>
        </div>
        {!agreed && (
          <button className="btn-primary w-full" onClick={() => { setAgreed(true); onConfirm({ username: rec.username, unverified: true }); }}>
            Ha, davom etish
          </button>
        )}
      </div>
    );
  }

  /* ── input + preview ── */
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

      {/* Photo preview while typing — shown only when a photo is found */}
      {preview && !busy && (
        <div className="flex items-center gap-3 rounded-xl bg-white/5 px-3 py-2.5 animate-in fade-in slide-in-from-top-1 duration-200">
          <img
            src={preview.photo}
            alt=""
            className="h-9 w-9 rounded-full object-cover ring-2 ring-gold-400/30 shrink-0"
          />
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-white/90">{preview.name}</p>
            <p className="text-xs text-white/40">@{clean}</p>
          </div>
        </div>
      )}

      {/* Spinner skeleton while full resolve runs */}
      {busy && (
        <div className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
          <span className="h-9 w-9 animate-pulse rounded-full bg-white/10 shrink-0" />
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

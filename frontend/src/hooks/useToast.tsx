"use client";
import { CheckCircle2, XCircle } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { haptic } from "@/services/telegram";

type Toast = { id: number; kind: "ok" | "err"; text: string };
const Ctx = createContext<(kind: Toast["kind"], text: string) => void>(() => {});
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setItems((s) => [...s.slice(-2), { id, kind, text }]);
    haptic(kind === "ok" ? "success" : "error");
    setTimeout(() => setItems((s) => s.filter((t) => t.id !== id)), 3200);
  }, []);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed inset-x-0 top-3 z-50 flex flex-col items-center gap-2 px-4" style={{ marginTop: "env(safe-area-inset-top)" }}>
        {items.map((t) => (
          <div key={t.id} className="toast-in pointer-events-auto flex max-w-sm items-center gap-2.5 rounded-2xl border border-white/10 bg-ink-700 px-4 py-3 text-sm font-medium shadow-card">
            {t.kind === "ok" ? <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-400" /> : <XCircle className="h-5 w-5 shrink-0 text-rose-400" />}
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

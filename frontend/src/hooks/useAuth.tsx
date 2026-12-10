"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, setToken } from "@/services/api";
import { initTelegram, tg } from "@/services/telegram";
import type { Profile } from "@/types";

type Auth = { status: "loading" | "ready" | "error"; profile: Profile | null; error: string };
const Ctx = createContext<Auth>({ status: "loading", profile: null, error: "" });
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Auth>({ status: "loading", profile: null, error: "" });
  useEffect(() => {
    let cancelled = false;
    (async () => {
      // Wait briefly for the Telegram SDK script, then authenticate ONLY with signed initData.
      for (let i = 0; i < 20 && !tg()?.initData; i++) await new Promise((r) => setTimeout(r, 100));
      initTelegram();
      const initData = tg()?.initData;
      if (!initData) { if (!cancelled) setState({ status: "error", profile: null, error: "not_in_telegram" }); return; }
      try {
        const r = await api<{ token: string; profile: Profile }>("/api/auth/telegram/", { method: "POST", body: { init_data: initData }, auth: false });
        setToken(r.token);
        if (!cancelled) setState({ status: "ready", profile: r.profile, error: "" });
      } catch (e) {
        if (!cancelled) setState({ status: "error", profile: null, error: e instanceof Error ? e.message : "error" });
      }
    })();
    return () => { cancelled = true; };
  }, []);
  return <Ctx.Provider value={state}>{children}</Ctx.Provider>;
}

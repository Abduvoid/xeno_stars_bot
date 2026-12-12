"use client";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Logo } from "@/components/Art";
import { BottomNav } from "@/components/BottomNav";
import { Scenery } from "@/components/Scenery";
import { Snow } from "@/components/Snow";
import { EmojiThemeProvider } from "@/components/TgEmoji";
import { ErrorState, StarLoader } from "@/components/ui";
import { AuthProvider, useAuth } from "@/hooks/useAuth";
import { ToastProvider } from "@/hooks/useToast";
import { tg } from "@/services/telegram";

/** Telegram's native back button on every page except home. */
function NativeBack() {
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    const b = tg()?.BackButton;
    if (!b) return;
    if (path === "/") { b.hide(); return; }
    const go = () => (window.history.length > 1 ? router.back() : router.push("/"));
    b.show(); b.onClick(go);
    return () => b.offClick(go);
  }, [path, router]);
  return null;
}

function Gate({ children }: { children: ReactNode }) {
  const { status, error } = useAuth();
  if (status === "loading") return <StarLoader label="Yuklanmoqda…" />;
  if (status === "error")
    return (
      <div className="mx-auto mt-16 max-w-sm space-y-6 px-4 text-center">
        <div className="flex justify-center"><Logo size={40} /></div>
        <ErrorState text={error === "not_in_telegram" ? "Bu ilova faqat Telegram ichida ishlaydi. Botdagi «Ilovani ochish» tugmasi orqali kiring." : "Kirishda xatolik. Ilovani Telegram'da qayta oching."} />
      </div>
    );
  return <>{children}</>;
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  return (
    <AuthProvider><ToastProvider><EmojiThemeProvider>
      <Scenery />
      <Snow />
      <Gate>
        <NativeBack />
        {/* key=path replays the light enter animation on navigation */}
        <main key={path} className="enter mx-auto max-w-xl px-4 pb-32 pt-3">{children}</main>
        <BottomNav />
      </Gate>
    </EmojiThemeProvider></ToastProvider></AuthProvider>
  );
}

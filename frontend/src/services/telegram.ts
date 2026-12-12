type TgWebApp = {
  initData: string; ready(): void; expand(): void; colorScheme: "light" | "dark"; version?: string;
  setHeaderColor?(c: string): void; setBackgroundColor?(c: string): void; setBottomBarColor?(c: string): void;
  disableVerticalSwipes?(): void;
  initDataUnsafe?: { user?: { first_name?: string; photo_url?: string } };
  HapticFeedback?: { notificationOccurred(t: "success" | "error" | "warning"): void; impactOccurred(s: "light" | "medium" | "soft"): void; selectionChanged(): void };
  BackButton?: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void };
  openTelegramLink?(url: string): void;
};
declare global { interface Window { Telegram?: { WebApp?: TgWebApp } } }

export const tg = (): TgWebApp | undefined => (typeof window === "undefined" ? undefined : window.Telegram?.WebApp);

const BG = "#060B16";
export function initTelegram() {
  const w = tg();
  if (!w) return;
  w.ready(); w.expand();
  try { w.setHeaderColor?.(BG); w.setBackgroundColor?.(BG); w.setBottomBarColor?.(BG); w.disableVerticalSwipes?.(); } catch { /* old clients */ }
}
export const haptic = (t: "success" | "error" | "warning") => tg()?.HapticFeedback?.notificationOccurred(t);
export const tap = () => { try { tg()?.HapticFeedback?.impactOccurred("light"); } catch { /* old clients */ } };
export const tgPhoto = () => tg()?.initDataUnsafe?.user?.photo_url || "";

export function openLink(url: string) {
  const w = tg();
  if (url.startsWith("https://t.me/") && w?.openTelegramLink) w.openTelegramLink(url); else window.open(url, "_blank");
}
export function openSupport(username: string, message?: string) {
  openLink(`https://t.me/${username.replace(/^@/, "")}${message ? `?text=${encodeURIComponent(message)}` : ""}`);
}

/**
 * "Lite" mode for weak phones: the same winter look without endless animations.
 * Telegram for Android reports the phone's class in the user agent ("...; LOW)"); other clients are judged by
 * cores and memory; "reduce motion" counts too.
 */
export function isLite(): boolean {
  if (typeof window === "undefined") return false;
  const nav = navigator as Navigator & { deviceMemory?: number };
  return /Telegram-Android\/.*;\s*(LOW|AVERAGE)\)/i.test(nav.userAgent)
    || (nav.hardwareConcurrency || 8) <= 4
    || (nav.deviceMemory || 8) <= 3
    || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

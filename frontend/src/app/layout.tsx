import type { Metadata, Viewport } from "next";
import { Inter, Unbounded } from "next/font/google";
import Script from "next/script";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import "@/styles/globals.css";

// Self-hosted at build time by next/font: no request to Google from the phone, no layout shift.
const inter = Inter({ subsets: ["latin", "latin-ext", "cyrillic"], variable: "--font-inter", display: "swap" });
const display = Unbounded({ subsets: ["latin", "latin-ext", "cyrillic"], weight: ["600", "700", "800"], variable: "--font-display", display: "swap" });

export const metadata: Metadata = { title: "XENO STARS", description: "Telegram Stars, Premium va Gift — bir necha soniyada" };
export const viewport: Viewport = { width: "device-width", initialScale: 1, maximumScale: 1, viewportFit: "cover", themeColor: "#050507" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="uz" className={`${inter.variable} ${display.variable}`}>
      <head><Script src="https://telegram.org/js/telegram-web-app.js" strategy="beforeInteractive" /></head>
      <body><Shell>{children}</Shell></body>
    </html>
  );
}

import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // XENO STARS: near-black surfaces (cheap to paint, OLED friendly), gold for Stars, violet for Premium
        ink: { 950: "#050507", 900: "#0B0B0F", 800: "#131318", 700: "#1B1B22", 600: "#25252E", 500: "#32323D" },
        navy: { 950: "#050507", 900: "#0B0B0F", 800: "#131318", 700: "#1B1B22" },
        electric: { 300: "#C4B5FD", 400: "#A78BFA", 500: "#8B5CF6", 600: "#7C3AED" },
        gold: { 200: "#FDF0C4", 300: "#FBE08A", 400: "#F5C451", 500: "#E5A91F", 600: "#B7820F" },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        display: ["var(--font-display)", "var(--font-inter)", "system-ui", "sans-serif"],
      },
      boxShadow: {
        glow: "0 8px 28px -10px rgba(139,92,246,.55)",
        gold: "0 10px 30px -12px rgba(245,196,81,.65)",
        card: "0 1px 0 rgba(255,255,255,.04) inset, 0 12px 32px -18px rgba(0,0,0,.9)",
      },
    },
  },
  plugins: [],
};
export default config;

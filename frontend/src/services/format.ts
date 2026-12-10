/** Integer UZS only: no floating-point money. */
export function uzs(n: number): string {
  const sign = n < 0 ? "-" : "";
  return sign + Math.abs(Math.trunc(n)).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " so'm";
}
export function parseAmount(raw: string): number | null {
  const digits = raw.replace(/\s/g, "");
  return /^\d{1,12}$/.test(digits) ? Number(digits) : null;
}
export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("uz-UZ", { dateStyle: "medium", timeStyle: "short" });
}

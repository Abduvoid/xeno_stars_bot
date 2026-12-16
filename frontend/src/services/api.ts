export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) { super(message); }
}

let token: string | null = null;
export const setToken = (t: string | null) => { token = t; };
export const getToken = () => token;

export async function api<T>(path: string, opts: { method?: string; body?: unknown; form?: FormData; auth?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  if (opts.auth !== false && token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try { res = await fetch(path, { method: opts.method ?? "GET", headers, body }); }
  catch { throw new ApiError("network", "Tarmoq xatosi. Internetni tekshiring.", 0); }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error;
    const msg = e?.message ?? data?.detail ?? (data && typeof data === "object" ? Object.values(data).flat().join(" ") : "Xatolik");
    throw new ApiError(e?.code ?? "error", String(msg), res.status);
  }
  return data as T;
}

export const ERR_UZ: Record<string, string> = {
  amount_out_of_range: "Summa ruxsat etilgan oraliqdan tashqarida.",
  card_limits: "Bu karta uchun summa chegarasidan tashqarida.",
  card_unavailable: "Bu karta hozir mavjud emas.",
  too_many_open: "Yakunlanmagan to'lovlar juda ko'p.",
  bad_receipt: "Chek yaroqsiz (JPG, PNG, WEBP yoki PDF, 5 MB gacha).",
  invalid_state: "Bu amal hozirgi holatda mumkin emas.",
  invalid_init_data: "Telegram ma'lumotlari tasdiqlanmadi.",
  network: "Tarmoq xatosi. Internetni tekshiring.",
  invalid_cost: "Tannarxni butun son bilan kiriting, masalan 40000.",
  invalid_recipient: "Username noto'g'ri yoki foydalanuvchiga tegishli emas.",
  recipient_unconfirmed: "Username tekshirilmadi. Avval tasdiqlang.",
  invalid_quantity: "Miqdor ruxsat etilgan oraliqdan tashqarida.",
  insufficient_funds: "Balans yetarli emas.",
  gift_unavailable: "Bu gift hozir mavjud emas.",
  price_not_configured: "Bu muddat narxi hali belgilanmagan. Admin bilan bog'laning.",
  forbidden_target: "Bu hisobni bu yerdan o'zgartirib bo'lmaydi.",
  gift_in_use: "Bu giftga buyurtmalar bor. O'chirish o'rniga mavjud emas deb belgilang.",
  card_in_use: "Bu kartaga depozitlar bog'langan. O'chirish o'rniga o'chirib qo'ying (faol emas).",
  bad_image: "Rasm yaroqsiz (JPG, PNG yoki WEBP, 10 MB gacha).",
  review_too_long: "Mijoz fikri juda uzun (500 belgigacha).",
  proof_required: "Rasm yuklang yoki mijoz fikrini yozing.",
  reference_required: "Yetkazish havolasi yoki ID kiritilishi shart.",
  idempotency_conflict: "So'rov o'zgargan. Sahifani yangilab qayta urinib ko'ring.",
};
export const errText = (e: unknown) => e instanceof ApiError ? (ERR_UZ[e.code] ?? "Xatolik yuz berdi. Qayta urinib ko'ring.") : "Xatolik yuz berdi.";

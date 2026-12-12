export type NftLook = { name: string; title: string; number: number; model: string; center_color: number; edge_color: number };
export type Listing = NftLook & {
  id: string; price: number; buyer_total: number; fee_payer: "seller" | "buyer"; fee_percent: number;
  transfer_payer: "seller" | "buyer"; transfer_stars: number; transfer_cost: number;
  status: "active" | "awaiting_transfer" | "completed" | "cancelled" | "refunded"; role: "seller" | "buyer" | null;
  seller_amount?: number; fee?: number; buyer_username?: string | null; seller_username?: string; seller_tg?: number; buyer_tg?: number | null;
};
export type MyNfts = { fee_percent: number | null; transfer_stars: number; transfer_cost: number; nfts: (NftLook & { listing: Listing | null })[] };
export type Withdrawal = { id: string; amount: number; card_last4: string; status: "pending" | "paid" | "rejected"; card_number?: string; username?: string; telegram_id?: number };
export type Withdrawals = { withdrawable: number; min: number | null; items: Withdrawal[] };

export const STATUS_LABEL: Record<Listing["status"], string> = {
  active: "Sotuvda", awaiting_transfer: "O'tkazish kutilmoqda", completed: "Yakunlangan", cancelled: "Olib tashlangan", refunded: "Qaytarilgan",
};

export const MARKET_ERR: Record<string, string> = {
  gifts_unavailable: "Telegram'dan NFT'lar olinmadi. Birozdan so'ng urinib ko'ring.",
  nft_not_owned: "Bu NFT profilingizda ko'rinmayapti.",
  nft_gone: "Sotuvchida bu NFT endi yo'q. E'lon olib tashlandi.",
  username_required: "NFT olish uchun Telegram sozlamalarida username o'rnating, keyin Mini App'ni qayta oching.",
  own_listing: "O'zingizning NFT'ingizni sotib ololmaysiz.",
  price_changed: "Narx o'zgargan. Sahifani yangilang.",
  not_transferred: "NFT xaridor profilida hali ko'rinmayapti.",
  invalid_card: "Karta raqami 16 ta raqam bo'lishi kerak.",
  not_withdrawable: "Faqat NFT sotuvidan tushgan pulni yechish mumkin.",
  below_min_withdrawal: "Summa minimal yechish miqdoridan kam.",
  invalid_amount: "Summani to'g'ri kiriting.",
  price_not_configured: "Komissiya hali belgilanmagan. Admin bilan bog'laning.",
};

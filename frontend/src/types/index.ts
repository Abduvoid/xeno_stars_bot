export type Profile = { telegram_id: number; tg_username: string; first_name: string; photo_url: string; date_joined: string; is_staff: boolean; is_superuser: boolean };
export type WalletInfo = { balance: number; currency: string; pending_deposits: number };
export type Card = { id: number; name: string; bank_name: string; card_number: string; holder_name: string; instructions: string; is_default: boolean; min_payment: number | null; max_payment: number | null };
export type DepositStatus = "pending" | "under_review" | "approved" | "rejected" | "cancelled" | "expired";
export type Deposit = { id: string; number?: number; expires_at?: string | null; card_number?: string; holder_name?: string; bank_name?: string; amount: number; status: DepositStatus; card_name: string; card_last4: string; reject_reason: string; created_at: string; requested_amount?: number | null; auto_confirm?: boolean };
export type Tx = { id: string; tx_type: string; amount: number; balance_after: number; reference: string; description: string; created_at: string };
export type PublicSettings = { stars_unit_price: number | null; premium_1m_price: number | null; premium_3m_price: number | null; premium_6m_price: number | null; premium_12m_price: number | null; min_deposit: number; max_deposit: number; admin_username: string; channel_url: string };
export type Recipient = { username: string; state: "verified" | "unverified" | "invalid"; display_name: string; message: string; photo_url: string | null };
export type StarsPackages = { unit_price: number | null; min_qty: number; max_qty: number; packages: { id: number; quantity: number; price: number }[] };
export type Gift = { id: number; name: string; description: string; image_url: string; category: string; price: number; is_available: boolean };
export type GiftList = { categories: string[]; gifts: Gift[] };
export type OrderStatus = "processing" | "manual_processing" | "completed" | "failed";
export type Order = { id: string; kind: "stars" | "gift" | "premium"; months: number | null; recipient_username: string; recipient_verified: boolean; quantity: number | null; gift_name: string | null; unit_price: number; total_price: number; status: OrderStatus; failure_reason: string; created_at: string; completed_at: string | null };
export type PremiumPlans = { plans: { months: number; price: number | null }[]; admin_username: string };
export type Referrals = { link: string; goal: number; invited: number; qualified: number; progress: number; rewards_sent: number; rewards_pending: number; friends: { name: string; qualified: boolean }[] };

// ---------------- admin ----------------
export type Paged<T> = { count: number; results: T[] };
export type AdminDeposit = Deposit & { user_id: number; telegram_id: number | null; tg_username: string; has_receipt: boolean; reviewed_at: string | null };
export type AdminOrder = Order & { user_id: number; telegram_id: number | null; tg_username: string; supplier_name: string | null; external_id: string; attempts: number; last_error: string; has_proof: boolean; review: string; cost_price: number | null };
export type AdminUser = { id: number; telegram_id: number | null; tg_username: string; first_name: string; phone: string; is_staff: boolean; is_superuser: boolean; is_blocked: boolean; date_joined: string; balance: number; spent: number; orders_count: number };
export type AdminUserDetail = AdminUser & { transactions: Tx[]; orders: AdminOrder[]; deposits: AdminDeposit[] };
export type Stats = {
  days: number; since: string;
  users: { total: number; new: number; blocked: number; buyers: number };
  wallets: { total_balance: number; adjusted: number };
  profit: { net: number; sales: number; cost: number; nft_fees: number; referral_gifts: number;
    missing: { count: number; sales: number; orders: Pick<AdminOrder, "id" | "kind" | "quantity" | "months" | "gift_name" | "total_price" | "recipient_username">[] } };
  deposits: { approved_sum: number; approved_count: number; under_review: number; pending: number };
  orders: { by_status: Record<OrderStatus, number>; created: number; completed: number; sales: number; refunded: number; held: number; by_kind: Record<"stars" | "gift" | "premium", { count: number; sales: number; profit: number }> };
  series: { date: string; sales: number; profit: number; orders: number; deposits: number }[];
};
export type Funds = { ton: number | null; stars_left: number | null; bot_stars: number | null };
export type AdminCard = Omit<Card, "id"> & { id: number; is_active: boolean; priority: number };
export type StarsPackage = { id: number; quantity: number; is_active: boolean; sort_order: number };
export type AdminGift = Gift & { supplier: number | null; supplier_ref: string; sort_order: number; star_count: number | null; auto_price: boolean; in_stock: boolean };
export type Supplier = { id: number; name: string; slug: string; kind: string; is_active: boolean; priority: number; created_at: string; adapter_available: boolean; tx_counts: Record<string, number> };
export type AuditEntry = { id: number; actor: string; action: string; target_type: string; target_id: string; metadata: Record<string, unknown>; created_at: string };

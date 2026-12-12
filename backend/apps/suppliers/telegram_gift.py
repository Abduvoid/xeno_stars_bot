"""Delivers catalogue gifts with the Bot API method sendGift, paid from the bot's own Star balance.

sendGift has no idempotency key and no status lookup, so an attempt with an unknown outcome is NEVER repeated:
it goes to the admin. "Delivered" means Telegram answered ok to sendGift, nothing less."""
import logging

from apps.notifications import telegram
from apps.users.models import User
from .base import SupplierNotSent, SupplierRequest, SupplierResult, SupplierService

log = logging.getLogger(__name__)


def _manual(reason: str, sent_possible=False) -> SupplierResult:
    return SupplierResult("manual", message=reason, raw={"reason": reason, "not_sent": not sent_possible})


def _recipient_id(username: str) -> int | None:
    """The Telegram id of someone who pressed /start and STILL owns this username."""
    for tid in User.objects.filter(tg_username__iexact=username, telegram_id__isnull=False).values_list("telegram_id", flat=True):
        try:
            chat = telegram.call_api("getChat", {"chat_id": tid})
        except telegram.TelegramError:
            continue
        if (chat.get("username") or "").lower() == username.lower():
            return tid
    return None


class TelegramGiftSupplier(SupplierService):
    def submit(self, req: SupplierRequest) -> SupplierResult:
        uid = _recipient_id(req.recipient_username)
        if uid is None:
            return _manual("Qabul qiluvchi botga /start bosmagan")
        try:
            balance = telegram.call_api("getMyStarBalance", {})["amount"]
        except telegram.TelegramError as e:
            raise SupplierNotSent(str(e))
        if balance < (req.star_count or 0):
            return _manual(f"Botda Stars yetarli emas: {balance} / {req.star_count}")
        try:
            ok = telegram.call_api("sendGift", {"user_id": uid, "gift_id": req.gift_ref})
        except telegram.TelegramError as e:
            if e.retry_after:
                raise SupplierNotSent(str(e))  # rate limited: rejected before anything was bought
            if e.permanent:
                return _manual(f"Telegram rad etdi: {e}")
            return _manual("Javob kelmadi: gift ketgan-ketmaganini tekshiring", sent_possible=True)
        if ok is not True:
            return _manual("Telegram tasdiqlamadi: tekshiring", sent_possible=True)
        return SupplierResult("delivered", external_id=f"gift:{req.request_id}", raw={"user_id": uid})

    def check(self, req: SupplierRequest) -> SupplierResult:
        return _manual("Oldingi urinish natijasi noma'lum: gift ketganini tekshiring", sent_possible=True)

    def get_balance(self):
        return None  # Stars, not so'm; the admin sees it in the bot's /admin

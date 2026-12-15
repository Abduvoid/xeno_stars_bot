"""Invite friends, get a gift: every REFERRAL_GOAL invited friends whose first order COMPLETED earn the inviter one
Telegram gift, sent with sendGift from the bot's own Stars.

A friend counts only once (conditional update on referral_qualified_at) and each reward exists once per (user, number).
sendGift has no idempotency key, so a send whose outcome is unknown is never repeated: it goes to the admin.
Only "nothing was sent" outcomes (not enough Stars, rate limit, no gift in the catalogue) are retried."""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.notifications import messages as msg
from apps.notifications import telegram
from apps.notifications.services import notify_admin, notify_user
from .models import ReferralReward, User

log = logging.getLogger(__name__)
R = ReferralReward.Status
RETRY_AFTER = timedelta(minutes=10)
PREFIX = "ref_"


def goal() -> int:
    return settings.REFERRAL_GOAL


def qualified_count(referrer) -> int:
    return User.objects.filter(referred_by=referrer, referral_qualified_at__isnull=False).count()


def attach(user, ref: str, created: bool) -> bool:
    """Link a brand-new account to whoever's invite link it came through."""
    ref = (ref or "").strip()
    if not created or not ref.startswith(PREFIX) or not ref[len(PREFIX):].isdigit():
        return False
    referrer = User.objects.filter(telegram_id=int(ref[len(PREFIX):]), is_blocked=False, is_active=True).first()
    if referrer is None or referrer.pk == user.pk:
        return False
    if not User.objects.filter(pk=user.pk, referred_by__isnull=True).update(referred_by=referrer):
        return False
    notify_user(referrer, "referral_joined", msg.referral_joined(user, qualified_count(referrer) % goal(), goal()))
    return True


def on_order_completed(order):
    """Call inside the transaction that marks the order COMPLETED."""
    u = order.user
    if not u.referred_by_id:
        return
    if not User.objects.filter(pk=u.pk, referral_qualified_at__isnull=True).update(referral_qualified_at=timezone.now()):
        return  # this friend already counted
    referrer = User.objects.select_for_update().get(pk=u.referred_by_id)  # one count at a time per inviter
    n = qualified_count(referrer)
    notify_user(referrer, "referral_qualified", msg.referral_qualified(u, n % goal(), goal()))
    if n % goal() == 0:
        reward, created = ReferralReward.objects.get_or_create(user=referrer, number=n // goal())
        if created:
            transaction.on_commit(lambda: _safe_deliver(reward.pk))


def _safe_deliver(reward_id):
    try:
        deliver(reward_id)
    except Exception:  # never break the order flow; the sweep or the admin picks it up
        log.exception("referral reward %s failed", reward_id)


def reward_gift():
    """The cheapest Telegram gift on sale in the catalogue (kept fresh by gifts.catalog.sync)."""
    from apps.gifts.models import Gift
    return (Gift.objects.filter(star_count__isnull=False, in_stock=True, is_available=True).exclude(supplier_ref="")
            .order_by("star_count", "id").first())


def _finish(r, status, note="", admin_why=""):
    r.status, r.note = status, note[:255]
    r.save(update_fields=["status", "note", "gift_ref", "star_count", "sent_at", "updated_at"])
    if admin_why:
        notify_admin("referral_reward", msg.admin_referral_reward(r, admin_why))
    return status


def deliver(reward_id) -> str:
    was = ReferralReward.objects.filter(pk=reward_id).values_list("status", flat=True).first()
    if not ReferralReward.objects.filter(pk=reward_id, status__in=[R.PENDING, R.WAITING]).update(status=R.SENDING):
        return "skipped"
    r = ReferralReward.objects.select_related("user").get(pk=reward_id)
    first = was == R.PENDING  # tell the admin about a "waiting" reason once, not on every retry

    gift = reward_gift()
    if gift is None:
        why = "Katalogda sotuvdagi Telegram gift yo'q"
        return _finish(r, R.WAITING, why, why if first else "")
    try:
        balance = telegram.call_api("getMyStarBalance", {})["amount"]
    except telegram.TelegramError as e:
        return _finish(r, R.WAITING, f"Telegram: {e}")
    if balance < gift.star_count:
        why = f"Botda Stars yetarli emas: {balance} / {gift.star_count}. /admin → «Botga Stars qo'shish»"
        return _finish(r, R.WAITING, why, why if first else "")

    r.gift_ref, r.star_count = gift.supplier_ref, gift.star_count
    try:
        ok = telegram.call_api("sendGift", {"user_id": r.user.telegram_id, "gift_id": gift.supplier_ref,
                                            "text": "RMR STARS: do'stlarni taklif qilganingiz uchun sovg'a!"})
    except telegram.TelegramError as e:
        if e.retry_after:
            return _finish(r, R.WAITING, f"Telegram: {e}")  # rate limited: rejected before anything was bought
        if e.permanent:
            return _finish(r, R.MANUAL, f"Telegram rad etdi: {e}", f"Telegram rad etdi: {e}")
        why = "Telegram javob bermadi: gift ketgan-ketmaganini tekshiring"
        return _finish(r, R.MANUAL, why, why)
    if ok is not True:
        why = "Telegram tasdiqlamadi: gift ketgan-ketmaganini tekshiring"
        return _finish(r, R.MANUAL, why, why)
    r.sent_at = timezone.now()
    _finish(r, R.SENT)
    notify_user(r.user, "referral_reward", msg.referral_reward_sent(goal()))
    return R.SENT


def sweep() -> int:
    """Retry rewards where nothing was sent yet (e.g. the admin has since added Stars to the bot)."""
    due = ReferralReward.objects.filter(status__in=[R.PENDING, R.WAITING], updated_at__lt=timezone.now() - RETRY_AFTER)
    return sum(deliver(pk) == R.SENT for pk in due.values_list("pk", flat=True)[:20])


def invite_link(user) -> str:
    """Empty when Telegram cannot be reached for the bot's username: the Mini App then offers a retry."""
    name = cache.get("bot_username")
    if not name:
        try:
            name = telegram.call_api("getMe", {}).get("username", "")
        except telegram.TelegramError:
            name = ""
        if name:
            cache.set("bot_username", name, 86400)
    return f"https://t.me/{name}?start={PREFIX}{user.telegram_id}" if name and user.telegram_id else ""


def summary(user) -> dict:
    friends = list(User.objects.filter(referred_by=user).order_by("-id")
                   .values("tg_username", "first_name", "referral_qualified_at")[:20])
    n = qualified_count(user)
    return {
        "ref_code": f"{PREFIX}{user.telegram_id}" if user.telegram_id else "",
        "link": invite_link(user),
        "goal": goal(),
        "invited": User.objects.filter(referred_by=user).count(),
        "qualified": n,
        "progress": n % goal(),
        "rewards_sent": user.referral_rewards.filter(status=R.SENT).count(),
        "rewards_pending": user.referral_rewards.exclude(status=R.SENT).count(),
        "friends": [{"name": f"@{f['tg_username']}" if f["tg_username"] else (f["first_name"] or "Foydalanuvchi"),
                     "qualified": f["referral_qualified_at"] is not None} for f in friends],
    }

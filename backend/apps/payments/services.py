import hashlib
import secrets
import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.cards.models import BankCard
from apps.dashboard import store
from apps.notifications import messages as msg
from apps.notifications.services import notify_admin, notify_user
from apps.wallet import services as wallet
from apps.wallet.errors import InvalidAmount, InvalidState, ServiceError
from apps.wallet.models import WalletTransaction
from . import sms as sms_parser
from .models import BankSms, Deposit

S = Deposit.Status
TASHKENT = ZoneInfo("Asia/Tashkent")
MAX_OPEN_DEPOSITS = 5
MAX_RECEIPT_BYTES = 5 * 1024 * 1024
_MAGIC = {".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n", ".pdf": b"%PDF"}


def create_deposit(user, card_id, amount):
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise InvalidAmount("Amount must be an integer (UZS)")
    lo, hi = store.require_int("min_deposit"), store.require_int("max_deposit")
    if not lo <= amount <= hi:
        raise InvalidAmount(f"Amount must be between {lo} and {hi} UZS", "amount_out_of_range")
    card = BankCard.objects.filter(pk=card_id, is_active=True).first()  # inactive cards never usable
    if card is None:
        raise ServiceError("Card not available", "card_unavailable", 404)
    if (card.min_payment and amount < card.min_payment) or (card.max_payment and amount > card.max_payment):
        raise InvalidAmount("Amount outside this card's limits", "card_limits")
    open_count = Deposit.objects.filter(user=user, status__in=[S.PENDING, S.UNDER_REVIEW]).count()
    if open_count >= MAX_OPEN_DEPOSITS:
        raise ServiceError("Too many open deposits", "too_many_open", 429)
    pay = amount
    if auto_mode() and _open_recent().filter(card=card, amount=amount).exists():
        pay = _unique_amount(card, amount)  # the round amount is taken by another open payment: make this one unique
    return Deposit.objects.create(user=user, card=card, amount=pay, requested_amount=amount)


def auto_mode() -> bool:
    return bool(settings.SMS_WEBHOOK_SECRET and settings.SMS_SENDERS)


def _open_recent():
    """Deposits a bank SMS may still pay. EXPIRED is included: money sent a bit late is still credited."""
    since = timezone.now() - timedelta(hours=settings.SMS_MATCH_HOURS)
    return Deposit.objects.filter(status__in=[S.PENDING, S.UNDER_REVIEW, S.EXPIRED], created_at__gte=since)


def expires_at(d):
    return d.created_at + timedelta(minutes=settings.DEPOSIT_TTL_MINUTES)


def expire_stale():
    """PENDING deposits past their deadline -> EXPIRED (user notified). UNDER_REVIEW ones wait for the admin."""
    cutoff = timezone.now() - timedelta(minutes=settings.DEPOSIT_TTL_MINUTES)
    done = 0
    for pk in list(Deposit.objects.filter(status=S.PENDING, created_at__lt=cutoff).values_list("pk", flat=True)[:500]):
        with transaction.atomic():
            d = Deposit.objects.select_for_update().select_related("user").filter(pk=pk, status=S.PENDING).first()
            if d is None:
                continue
            d.status = S.EXPIRED
            d.save(update_fields=["status", "updated_at"])
            notify_user(d.user, "deposit_expired", msg.deposit_expired(d))
            done += 1
    return done


def get_own(user, public_id):
    d = Deposit.objects.select_related("card").filter(public_id=public_id, user=user).first()
    if d is None:
        raise ServiceError("Deposit not found", "not_found", 404)
    if d.status == S.PENDING and timezone.now() >= expires_at(d):
        expire_stale()
        d.refresh_from_db()
    return d


def claim_paid(user, public_id, alert_admin=True):
    """User pressed "To'lovni tekshirish" in manual mode: ask the admin to look. Never credits anything."""
    get_own(user, public_id)  # applies the deadline first
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(public_id=public_id, user=user).first()
        if d.status == S.EXPIRED:
            raise ServiceError("Payment request expired", "deposit_expired", 409)
        if d.status != S.PENDING:
            return d  # already under review / approved: idempotent
        d.status = S.UNDER_REVIEW
        d.save(update_fields=["status", "updated_at"])
        if alert_admin:  # the bot sends its own alert with approve/reject buttons
            notify_admin("deposit_new", msg.admin_new_deposit(user, d.amount))
        return d


def _unique_amount(card, amount):
    """amount + a 1..999 so'm tail no other open deposit on this card uses, so one SMS identifies one deposit."""
    taken = set(_open_recent().filter(card=card, amount__gt=amount, amount__lt=amount + 1000)
                .values_list("amount", flat=True))
    free = [amount + t for t in range(1, 1000) if amount + t not in taken]
    if not free:
        raise ServiceError("Too many payments in progress, try again shortly", "too_many_open", 429)
    return free[secrets.randbelow(len(free))]


def _validate_receipt(f):
    name = (f.name or "").lower()
    ext = next((e for e in list(_MAGIC) + [".webp"] if name.endswith(e)), None)
    if ext is None:
        raise ServiceError("Receipt must be JPG, PNG, WEBP or PDF", "bad_receipt")
    if f.size > MAX_RECEIPT_BYTES:
        raise ServiceError("Receipt too large (max 5 MB)", "bad_receipt")
    head = f.read(12); f.seek(0)
    ok = head.startswith(_MAGIC[ext]) if ext in _MAGIC else (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    if not ok:
        raise ServiceError("Receipt content does not match its type", "bad_receipt")


def submit_receipt(user, public_id, file, alert_admin=True):
    _validate_receipt(file)
    get_own(user, public_id)  # applies the payment deadline
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(public_id=public_id, user=user).first()
        if d is None:
            raise ServiceError("Deposit not found", "not_found", 404)
        if d.status != S.PENDING:
            raise InvalidState(f"Deposit is {d.status}")
        d.receipt.save(f"{uuid.uuid4().hex}{file.name[file.name.rfind('.'):].lower()}", file, save=False)
        d.status = S.UNDER_REVIEW  # a receipt NEVER credits the wallet
        d.save()
        if alert_admin:  # the bot sends its own richer alert (receipt + buttons)
            notify_admin("deposit_new", msg.admin_new_deposit(user, d.amount))
        return d


def cancel_deposit(user, public_id):
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(public_id=public_id, user=user).first()
        if d is None:
            raise ServiceError("Deposit not found", "not_found", 404)
        if d.status != S.PENDING:
            raise InvalidState(f"Deposit is {d.status}")
        d.status = S.CANCELLED
        d.save()
        return d


def approve_deposit(admin, public_id):
    """Idempotent: approving an already-approved deposit returns it without a second credit.
    An admin may approve a deposit without a receipt too (they checked the bank app themselves)."""
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(public_id=public_id).first()
        if d is None:
            raise ServiceError("Deposit not found", "not_found", 404)
        return _approve(d, admin, "deposit.approve")


def _approve(d, admin, action, **meta):
    """Caller holds the row lock. admin=None means the SMS matcher."""
    if d.status == S.APPROVED:
        return d, False
    if d.status not in (S.PENDING, S.UNDER_REVIEW, S.EXPIRED):  # expired = paid late, still real money
        raise InvalidState(f"Cannot approve a deposit that is {d.status}")
    _, created = wallet.credit(d.user, d.amount, WalletTransaction.Type.DEPOSIT,
                               key=f"deposit:{d.public_id}", reference=str(d.public_id),
                               description="Deposit approved")
    d.status, d.reviewed_by, d.reviewed_at = S.APPROVED, admin, timezone.now()
    d.save()
    store.audit(admin, action, d, amount=d.amount, credited=created, **meta)
    if created:
        notify_user(d.user, "deposit_approved", msg.deposit_approved(d.amount))
        today = _today_approved()
        notify_admin("deposit_done", msg.admin_deposit_done(d, admin is None, today["n"], today["total"] or 0))
    return d, created


def _today_approved():
    start = timezone.now().astimezone(TASHKENT).replace(hour=0, minute=0, second=0, microsecond=0)
    return Deposit.objects.filter(status=S.APPROVED, reviewed_at__gte=start).aggregate(n=Count("id"), total=Sum("amount"))


def reject_deposit(admin, public_id, reason=""):
    with transaction.atomic():
        d = Deposit.objects.select_for_update().filter(public_id=public_id).first()
        if d is None:
            raise ServiceError("Deposit not found", "not_found", 404)
        if d.status == S.REJECTED:
            return d
        if d.status not in (S.PENDING, S.UNDER_REVIEW):
            raise InvalidState(f"Cannot reject a deposit that is {d.status}")
        d.status, d.reject_reason = S.REJECTED, reason[:255]
        d.reviewed_by, d.reviewed_at = admin, timezone.now()
        d.save()
        store.audit(admin, "deposit.reject", d, reason=reason[:255])
        notify_user(d.user, "deposit_rejected", msg.deposit_rejected(d.amount, reason))
        return d


def _fingerprint(sender, text, stamp):
    return hashlib.sha256(f"{sender}\x00{text}\x00{stamp}".encode()).hexdigest()


def ingest_sms(sender: str, text: str, stamp: str = "") -> BankSms | None:
    """Store a forwarded bank SMS and, when it safely identifies exactly one open deposit, credit it.
    Returns None for a duplicate delivery. Never credits on doubt: doubtful SMS go to the admin."""
    sender, text = (sender or "").strip()[:64], (text or "").strip()[:2000]
    fp = _fingerprint(sender, text, stamp or "")
    if BankSms.objects.filter(fingerprint=fp).exists():
        return None
    p = sms_parser.parse(text)
    row = BankSms(sender=sender, text=text, fingerprint=fp, amount=p.amount, card_last4=p.card_last4 or "",
                  direction=p.direction)
    row.txn_key = p.txn_key()  # unique: the same operation reported by a second source fails to save = duplicate

    def finish(status, note="", deposit=None):
        row.status, row.note, row.deposit = status, note[:255], deposit
        try:
            with transaction.atomic():
                row.save()
        except IntegrityError:  # the same SMS raced in twice
            return None
        return row

    if sender.lower() not in settings.SMS_SENDERS:
        return finish(BankSms.Status.IGNORED, "sender not in SMS_SENDERS")
    if p.direction == "debit":
        return finish(BankSms.Status.IGNORED, "outgoing payment")
    if p.direction != "credit":
        return _review(finish, "could not tell whether money came in")
    if p.amount is None:
        return _review(finish, "no whole-so'm amount found")

    with transaction.atomic():
        qs = _open_recent().select_for_update().filter(amount=p.amount).select_related("card", "user")
        if p.card_last4:
            qs = qs.filter(card__card_number__endswith=p.card_last4)
        found = list(qs[:2])
        if len(found) != 1:
            return _review(finish, "no open deposit with this amount" if not found else "several deposits match")
        d = found[0]
        if d.amount > settings.SMS_AUTO_MAX:
            return _review(finish, f"amount above SMS_AUTO_MAX ({settings.SMS_AUTO_MAX})", d)
        if not finish(BankSms.Status.MATCHED, "auto-approved", d):
            return None
        _approve(d, None, "deposit.auto_approve", sms_id=row.pk)
        return row


def _review(finish, why, deposit=None):
    row = finish(BankSms.Status.REVIEW, why, deposit)
    if row is not None:
        notify_admin("sms_review", msg.admin_sms_review(why, row.amount))
    return row

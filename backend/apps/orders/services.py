"""Order lifecycle. Invariants (each covered by tests):
  * funds are debited exactly once, atomically with order creation (idempotency key per user);
  * COMPLETED only on verified supplier delivery or explicit admin confirmation;
  * refunds happen exactly once (ledger idempotency key), only for FAILED orders;
  * one supplier call at a time per order (lease); an ambiguous earlier attempt is resolved with check()
    before any re-submit; an admin cannot fail an order that is still PROCESSING (a call may be in flight).
"""
import logging
import uuid
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.dashboard import store
from apps.gifts import catalog
from apps.gifts.models import Gift
from apps.notifications import messages as msg
from apps.notifications.services import notify_admin, notify_channel, notify_user
from apps.users import referrals
from apps.suppliers import registry
from apps.suppliers.base import (SupplierNoFunds, SupplierNotSent, SupplierPermanentError, SupplierRequest, SupplierResult,
                                 SupplierTemporaryError)
from apps.suppliers.models import SupplierTransaction as STx
from apps.users import recipients
from apps.wallet import services as wallet
from apps.wallet.errors import IdempotencyConflict, InvalidAmount, InvalidState, ServiceError
from apps.wallet.models import WalletTransaction
from .models import Order

log = logging.getLogger(__name__)
S = Order.Status
LEASE = timedelta(minutes=5)  # longer than a purchase call (120 s) + its follow-up status checks (~30 s)
MAX_ATTEMPTS = 6
PENDING_TIMEOUT = timedelta(hours=24)
NO_FUNDS_REASON = "TON yetarli emas"  # shown to the customer: see messages.order_failed


def validate_recipient(raw, confirm_unverified):
    r = recipients.resolve(raw)
    if r.state == "invalid":
        raise ServiceError(r.message, "invalid_recipient")
    if r.state == "unverified" and not confirm_unverified:
        raise ServiceError(r.message, "recipient_unconfirmed")
    return r


def _same(o, kind, username, quantity, gift_id, months):
    return ((o.kind, o.recipient_username.lower(), o.quantity, o.gift_id, o.months)
            == (kind, username.lower(), quantity, gift_id, months))


PREMIUM_MONTHS = (1, 3, 6, 12)


def create_order(user, kind, recipient_raw, idempotency_key, quantity=None, gift_id=None, confirm_unverified=False,
                 months=None):
    if not (isinstance(idempotency_key, str) and 8 <= len(idempotency_key) <= 64):
        raise ServiceError("idempotency_key (8-64 chars) required", "idempotency_key_required")
    username = recipients.normalize(recipient_raw)
    if username is None:
        raise ServiceError("Username formati noto'g'ri", "invalid_recipient")

    if kind == Order.Kind.STARS:
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise InvalidAmount("Quantity must be an integer", "invalid_quantity")
        gift_id = months = None
    elif kind == Order.Kind.GIFT:
        quantity = months = None
    else:
        quantity = gift_id = None
        if type(months) is not int or months not in PREMIUM_MONTHS:  # bool is an int subclass
            raise ServiceError("Invalid duration", "invalid_months")

    existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first()
    if existing:
        if not _same(existing, kind, username, quantity, gift_id, months):
            raise IdempotencyConflict("Idempotency key reused with different parameters")
        return existing, False

    if kind == Order.Kind.STARS:
        lo, hi = store.require_int("stars_min_qty"), store.require_int("stars_max_qty")
        if not lo <= quantity <= hi:
            raise InvalidAmount(f"Quantity must be between {lo} and {hi}", "invalid_quantity")
        gift, unit = None, store.require_int("stars_unit_price")
        total = quantity * unit
    elif kind == Order.Kind.PREMIUM:
        gift, unit = None, store.require_int(f"premium_{months}m_price")  # unset 1-month price => clear error
        total = unit
    else:
        gift = Gift.objects.select_related("supplier").filter(pk=gift_id).first()
        if gift is None or not gift.is_available or not gift.in_stock:
            raise ServiceError("Gift is not available", "gift_unavailable", 409)
        unit = total = catalog.price_of(gift)
        if total is None:
            raise ServiceError("Gift price is not configured", "price_not_configured", 409)

    rec = validate_recipient(username, confirm_unverified)  # network call: outside the DB transaction
    try:
        with transaction.atomic():
            order = Order.objects.create(
                user=user, kind=kind, recipient_username=username, recipient_verified=(rec.state == "verified"),
                quantity=quantity, months=months, gift=gift, unit_price=unit, total_price=total, idempotency_key=idempotency_key)
            # The debit IS the reservation. If it fails the block rolls back: no order exists.
            wallet.debit(user, total, WalletTransaction.Type.PURCHASE, key=f"order:{order.public_id}:debit",
                         reference=str(order.public_id), description=f"Order {kind}")
    except IntegrityError:  # concurrent request with the same idempotency key won the race
        return Order.objects.get(user=user, idempotency_key=idempotency_key), False
    transaction.on_commit(lambda: dispatch(order.pk))
    return order, True


def dispatch(order_id):
    try:
        from .tasks import process_order_task
        process_order_task.delay(order_id)
    except Exception:  # broker unavailable: the sweeper picks the order up
        log.warning("could not enqueue order %s; sweeper will retry", order_id)


def _claim(order_id):
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").filter(pk=order_id).first()
        if o is None or o.status != S.PROCESSING:
            return None
        row, impl = registry.get_supplier(o)
        st, _ = STx.objects.select_for_update().get_or_create(order=o, supplier=row, defaults={"request_id": o.public_id})
        now = timezone.now()
        if (st.lease_until and st.lease_until > now) or (st.next_attempt_at and st.next_attempt_at > now):
            return None
        was_submitted = st.submitted_at is not None
        st.lease_until_before, st.lease_until = st.lease_until, now + LEASE
        if not was_submitted:
            st.submitted_at = now  # recorded BEFORE the call: if the outcome is unknown, check() first next time
        # Conditional write: SQLite ignores select_for_update, and a gift sent twice is paid twice.
        if not STx.objects.filter(pk=st.pk, lease_until=st.lease_until_before).update(
                lease_until=st.lease_until, submitted_at=st.submitted_at):
            return None
        req = SupplierRequest(request_id=str(o.public_id), kind=o.kind, recipient_username=o.recipient_username,
                              quantity=o.quantity, months=o.months, gift_ref=o.gift.supplier_ref if o.gift_id else "",
                              external_id=st.external_id, star_count=o.gift.star_count if o.gift_id else None)
        return o.pk, st.pk, impl, req, was_submitted


def process_order(order_id) -> str:
    claim = _claim(order_id)
    if claim is None:
        return "skipped"
    oid, stid, impl, req, was_submitted = claim
    try:
        res = impl.check(req) if was_submitted else None
        if res is None or res.state == "not_found":
            res = impl.submit(req)
    except SupplierPermanentError as e:
        STx.objects.filter(pk=stid).update(lease_until=None)
        fail_order(None, oid, f"Supplier rejected: {e}"[:255], system=True)
        return "failed"
    except SupplierNoFunds:
        if not was_submitted:  # nothing was bought: refund now and tell the customer, never leave them waiting
            STx.objects.filter(pk=stid).update(lease_until=None, submitted_at=None)
            fail_order(None, oid, NO_FUNDS_REASON, system=True)
            return "failed"
        return _record_error(oid, stid, "wallet balance too low")
    except Exception as e:  # temporary errors and anything unexpected are both retryable
        if not isinstance(e, SupplierTemporaryError):
            log.exception("unexpected supplier error for order %s", oid)
        if isinstance(e, SupplierNotSent) and not was_submitted:
            STx.objects.filter(pk=stid).update(submitted_at=None)  # first attempt, nothing left our side
        return _record_error(oid, stid, str(e) or type(e).__name__)
    return _apply(oid, stid, res)


def _record_error(oid, stid, error):
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift").get(pk=oid)
        st = STx.objects.select_for_update().get(pk=stid)
        st.attempts += 1
        st.last_error, st.lease_until = error[:255], None
        if o.status == S.PROCESSING and st.attempts >= MAX_ATTEMPTS:
            st.status, o.status = STx.Status.MANUAL, S.MANUAL_PROCESSING  # funds stay reserved; admin decides
            o.save()
            notify_admin("order_alert", msg.admin_order_alert(o, "Supplier ishlamayapti, qo'lda ko'rib chiqing"))
            result = "manual"
        else:
            st.next_attempt_at = timezone.now() + timedelta(seconds=min(60 * 2 ** (st.attempts - 1), 3600))
            result = "retry"
        st.save()
        return result


def _apply(oid, stid, res: SupplierResult):
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").get(pk=oid)
        st = STx.objects.select_for_update(of=("self",)).select_related("supplier").get(pk=stid)
        st.lease_until, st.raw = None, res.raw
        if res.external_id:
            st.external_id = res.external_id
        if o.status != S.PROCESSING:
            st.save()
            return "skipped"
        if res.state == "delivered" and res.external_id:
            st.status, o.status = STx.Status.DELIVERED, S.COMPLETED
            o.supplier, o.external_id, o.completed_at = st.supplier, res.external_id, timezone.now()
            st.save(); o.save()
            # The customer sees the result on the bot's order message itself; the report goes to the admin.
            notify_admin("order_completed", msg.admin_order_completed(o))
            notify_channel("channel_order", msg.channel_order_done(o))
            referrals.on_order_completed(o)
            return "completed"
        if res.state == "failed":
            st.status = STx.Status.FAILED
            st.save()
            _fail_locked(o, res.message or "Supplier reported failure", actor=None)
            return "failed"
        if res.state == "manual":
            st.status, o.status, o.supplier = STx.Status.MANUAL, S.MANUAL_PROCESSING, st.supplier
            if res.raw.get("not_sent"):
                st.submitted_at = None  # nothing left our side, so «requeue» may try again
            st.last_error = res.message[:255]
            st.save(); o.save()
            if not (o.kind == Order.Kind.PREMIUM and o.months == 1):  # the buyer already has the "contact admin" card
                notify_user(o.user, "order_manual", msg.order_manual(o))
            notify_admin("order_manual", msg.admin_order_manual(o, res.message))
            return "manual"
        st.status = STx.Status.PENDING  # pending / anything unverified never completes
        if timezone.now() - o.created_at > PENDING_TIMEOUT:
            st.status, o.status = STx.Status.MANUAL, S.MANUAL_PROCESSING
            o.save()
            notify_admin("order_alert", msg.admin_order_alert(o, "Supplier 24 soatdan beri tasdiqlamadi"))
        else:
            st.next_attempt_at = timezone.now() + timedelta(seconds=30)
        st.save()
        return "pending"


def apply_callback(stid, res: SupplierResult):
    """Apply a verified supplier callback. Idempotent: replays and late/conflicting callbacks never change a final order."""
    with transaction.atomic():
        st = STx.objects.select_for_update(of=("self",)).select_related("order", "order__gift").get(pk=stid)
        o = st.order
        if o.status == S.MANUAL_PROCESSING and res.state == "delivered" and res.external_id:
            # The supplier says it delivered an order we parked for a human: refunding it now would pay twice.
            notify_admin("order_alert", msg.admin_order_alert(o, f"Supplier yetkazganini bildirdi ({res.external_id}); qaytarishdan oldin tekshiring"))
            return "needs_review"
    return _apply(o.pk, stid, res)


def sweep_orders():
    return [process_order(i) for i in list(Order.objects.filter(status=S.PROCESSING).values_list("pk", flat=True)[:100])]


def _fail_locked(o, reason, actor):
    o.status, o.failure_reason = S.FAILED, reason[:255]
    o.save()
    wallet.credit(o.user, o.total_price, WalletTransaction.Type.REFUND, key=f"order:{o.public_id}:refund",
                  reference=str(o.public_id), description="Refund: order failed")
    store.audit(actor, "order.fail", o, reason=reason[:255], refunded=o.total_price)
    notify_user(o.user, "order_failed", msg.order_failed(o))


def fail_order(admin, order_id, reason, system=False):
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").filter(pk=order_id).first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        if o.status == S.FAILED:
            return o
        if o.status == S.COMPLETED:
            raise InvalidState("Completed orders cannot be failed")
        if not system and o.status != S.MANUAL_PROCESSING:
            raise InvalidState("Only manual-processing orders can be failed by an admin")
        _fail_locked(o, reason, None if system else admin)
        return o


MAX_PROOF_BYTES = 10 * 1024 * 1024  # Telegram's limit for sendPhoto
MAX_REVIEW = 500                    # a photo caption holds 1024 characters in total


def _image_ext(f) -> str:
    """The type comes from the content, never from the file name."""
    head = f.read(12)
    f.seek(0)
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    raise ServiceError("Image must be JPG, PNG or WEBP", "bad_image")


def _check_proof(photo, review):
    if len(review) > MAX_REVIEW:
        raise ServiceError("Review is too long", "review_too_long")
    if photo is not None and photo.size > MAX_PROOF_BYTES:
        raise ServiceError("Image is too large (max 10 MB)", "bad_image")
    return _image_ext(photo) if photo is not None else ""


def complete_manual(admin, order_id, reference, photo=None, review="", cost=None):
    """`photo` (delivery screenshot) and `review` (the customer's words) are public: they go to the orders channel."""
    reference, review = (reference or "").strip(), (review or "").strip()
    if not reference:
        raise ServiceError("A fulfilment reference is required", "reference_required")
    ext = _check_proof(photo, review)
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").filter(pk=order_id).first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        if o.status == S.COMPLETED:
            return o
        if o.status != S.MANUAL_PROCESSING:
            raise InvalidState(f"Order is {o.status}")
        o.status, o.external_id, o.completed_at = S.COMPLETED, f"manual:{reference[:100]}", timezone.now()
        if cost is None and o.kind == Order.Kind.PREMIUM and o.months == 1:
            cost = store.get_int("premium_1m_cost")  # no supplier sells it: the admin's fixed figure (may be unset)
        o.review, o.cost_price = review, cost
        if photo is not None:
            o.proof.save(f"{uuid.uuid4().hex}{ext}", photo, save=False)
        o.save()
        store.audit(admin, "order.complete_manual", o, reference=reference[:100], photo=photo is not None)
        notify_user(o.user, "order_completed", msg.order_completed(o))  # manual: the bot is no longer watching
        notify_channel("channel_order", msg.channel_order_done(o, manual=True), photo=o.proof.name)
        referrals.on_order_completed(o)
        return o


def publish_proof(admin, order_id, photo=None, review=""):
    """Customers write after delivery, so a completed order can still get a review and/or screenshot in the channel."""
    review = (review or "").strip()
    if photo is None and not review:
        raise ServiceError("Add a photo or a review", "proof_required")
    ext = _check_proof(photo, review)
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").filter(pk=order_id).first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        if o.status != S.COMPLETED:
            raise InvalidState("Only completed orders can be shown in the channel")
        o.review = review or o.review
        if photo is not None:
            o.proof.save(f"{uuid.uuid4().hex}{ext}", photo, save=False)
        o.save()
        store.audit(admin, "order.publish_proof", o, photo=photo is not None, review=bool(review))
        notify_channel("channel_order", msg.channel_order_proof(o), photo=o.proof.name if photo is not None else "")
        return o


def requeue(admin, order_id):
    with transaction.atomic():
        o = Order.objects.select_for_update().filter(pk=order_id).first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        if o.status != S.MANUAL_PROCESSING:
            raise InvalidState(f"Order is {o.status}")
        STx.objects.filter(order=o).update(attempts=0, next_attempt_at=None, lease_until=None, last_error="")
        o.status = S.PROCESSING
        o.save()
        store.audit(admin, "order.requeue", o)
        transaction.on_commit(lambda: dispatch(o.pk))
        return o

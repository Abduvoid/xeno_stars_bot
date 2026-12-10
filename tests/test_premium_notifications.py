import pytest
from apps.notifications import services as nsvc, telegram
from apps.notifications.models import Notification
from conftest import client_for


# ---- notification outbox
def test_outbox_delivers_and_does_not_resend(user, monkeypatch):
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda chat, text: sent.append((chat, text)))
    n = nsvc.notify_user(user, "x", "hello")
    assert nsvc.deliver(n.pk) == "sent" and nsvc.deliver(n.pk) == "skipped" and len(sent) == 1


def test_outbox_retries_transient_and_stops_on_permanent(user, monkeypatch):
    def boom(permanent):
        def f(chat, text): raise telegram.TelegramError("429", permanent=permanent, retry_after=5)
        return f
    n = nsvc.notify_user(user, "x", "hello")
    monkeypatch.setattr(telegram, "send_message", boom(False))
    assert nsvc.deliver(n.pk) == "pending"
    n.refresh_from_db()
    assert n.attempts == 1 and n.next_attempt_at is not None
    assert nsvc.deliver(n.pk) == "not_due"  # backoff respected
    Notification.objects.filter(pk=n.pk).update(next_attempt_at=None)
    monkeypatch.setattr(telegram, "send_message", boom(True))
    assert nsvc.deliver(n.pk) == "failed"  # e.g. user blocked the bot: do not retry forever


def test_telegram_error_never_leaks_token(monkeypatch):
    import httpx
    monkeypatch.undo()  # drop the autouse stub so the real call_api runs
    def fail(*a, **k): raise httpx.ConnectError("https://api.telegram.org/bot123456:TEST-TOKEN/sendMessage")
    monkeypatch.setattr(httpx, "post", fail)
    from django.test import override_settings
    with override_settings(BOT_TOKEN="123456:TEST-TOKEN"), pytest.raises(telegram.TelegramError) as e:
        telegram.call_api("sendMessage", {})
    assert "TEST-TOKEN" not in str(e.value)


def test_deposit_approval_notifies_user_once(user, staff, card, png):
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    c.post(f"/api/wallet/deposits/{d}/receipt/", {"receipt": png}, format="multipart")
    assert Notification.objects.filter(kind="deposit_new", chat_id=999).count() == 1
    s = client_for(staff)
    s.post(f"/api/admin/deposits/{d}/approve/"); s.post(f"/api/admin/deposits/{d}/approve/")
    assert Notification.objects.filter(kind="deposit_approved", chat_id=user.telegram_id).count() == 1


def test_bot_secret_suppresses_duplicate_admin_alert(user, card, png):
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    c.post(f"/api/wallet/deposits/{d}/receipt/", {"receipt": png}, format="multipart", HTTP_X_BOT_SECRET="test-bot-secret")
    assert not Notification.objects.filter(kind="deposit_new").exists()


def test_recipient_resolve_endpoint(user):
    c = client_for(user)
    assert c.post("/api/recipients/resolve/", {"username": "@bob_user"}, format="json").data["state"] == "verified"
    r = c.post("/api/recipients/resolve/", {"username": "no"}, format="json").data
    assert r["state"] == "invalid" and r["photo_url"] is None

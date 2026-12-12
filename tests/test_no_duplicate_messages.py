from apps.notifications import services, telegram
from apps.notifications.models import Notification


def test_a_second_sender_cannot_send_the_same_message(db, monkeypatch):
    sent = []

    def send(chat_id, text):
        sent.append(text)
        assert services.deliver(n.pk) == "not_due"  # the other process arrives while we are still sending

    monkeypatch.setattr(telegram, "send_message", send)
    n = Notification.objects.create(chat_id=1, kind="x", text="hi")
    assert services.deliver(n.pk) == "sent"
    assert services.deliver(n.pk) == "skipped" and sent == ["hi"]

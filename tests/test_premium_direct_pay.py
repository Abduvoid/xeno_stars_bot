import asyncio
from types import SimpleNamespace
from urllib.parse import unquote

from bot.handlers import shop
from bot.keyboards import shop as skb
from bot.services import texts

ORDER = {"id": "abcdef12-0000", "kind": "premium", "months": 1, "recipient_username": "ali_vali",
         "total_price": 43000, "status": "processing"}


def test_contact_button_opens_admin_chat_with_ready_message():
    kb = skb.contact_admin_kb("@boss", texts.premium_admin_message(ORDER))
    url = kb.inline_keyboard[0][0].url
    assert url.startswith("https://t.me/boss?text=") and " " not in url
    msg = unquote(url.split("?text=")[1])
    assert "1 oylik" in msg and "@ali_vali" in msg and "#abcdef12" in msg and "43 000" in msg


def test_pay_button_only_for_direct_pay():
    data = lambda kb: kb.inline_keyboard[0][0].callback_data
    assert data(skb.confirm_kb(False, True)) == "paynow"
    assert data(skb.confirm_kb(False)) == "topup" and data(skb.confirm_kb(True, True)) == "order:yes"


class State:
    def __init__(self, **d):
        self.d, self.cleared = d, False

    async def get_data(self):
        return self.d

    async def update_data(self, **kw):
        self.d.update(kw)

    async def set_state(self, s):
        pass

    async def clear(self):
        self.cleared = True


def test_one_month_order_shows_contact_card(monkeypatch):
    shown = []

    async def fake_show(event, text, markup=None):
        shown.append((text, markup))

    class Api:
        async def call(self, user, method, path, **kw):
            assert path == "/api/premium/orders/" and kw["json"]["months"] == 1
            return ORDER

        async def public_settings(self):
            return {"admin_username": "boss"}

    async def answer(*a, **kw):
        pass

    monkeypatch.setattr(shop, "show", fake_show)
    st = State(flow="premium", months=1, username="ali_vali", idem="k" * 32)
    asyncio.run(shop.place_order_now(Api(), SimpleNamespace(from_user=None, answer=answer), st))
    assert st.cleared and "@boss" in shown[0][0]
    assert shown[0][1].inline_keyboard[0][0].url.startswith("https://t.me/boss?text=")

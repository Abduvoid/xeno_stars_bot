import json
import asyncio
import httpx
import pytest
from types import SimpleNamespace

from bot.services import texts
from bot.services.api import ApiClient, ApiError

S = {"stars_unit_price": 190, "premium_1m_price": None, "premium_3m_price": 154875,
     "premium_6m_price": 215000, "premium_12m_price": 375000, "admin_username": "aexar_tm"}


def test_uzs_format():
    assert texts.uzs(154875) == "154 875 so'm" and texts.uzs(190) == "190 so'm"


@pytest.mark.parametrize("raw,exp", [("50000", 50000), ("50 000", 50000), ("50 000 so'm", 50000),
                                     ("abc", None), ("", None), ("9" * 20, None)])
def test_parse_amount(raw, exp):
    assert texts.parse_amount(raw) == exp


def test_help_text_uses_settings_not_hardcoded():
    t = texts.help_text(S)
    assert "1 Stars = 190 so'm" in t and "154 875 so'm" in t and "Admin belgilagan narx" in t and "@aexar_tm" in t
    t2 = texts.help_text({**S, "stars_unit_price": 205, "premium_1m_price": 60000})
    assert "205 so'm" in t2 and "60 000 so'm" in t2 and "190" not in t2


def test_error_text_fallback():
    assert "Xatolik" in texts.error_text("???") and "chek" in texts.error_text("bad_receipt").lower()


def _client(handler):
    return ApiClient("http://x", "sec", transport=httpx.MockTransport(handler))


def test_client_auth_caching_and_secret_header():
    calls = []

    def handler(req):
        calls.append(req)
        if req.url.path == "/api/bot/auth/":
            assert req.headers["x-bot-secret"] == "sec"
            return httpx.Response(200, json={"token": "T1"})
        assert req.headers["authorization"] == "Bearer T1"
        return httpx.Response(200, json={"balance": 5})

    async def go():
        c = _client(handler); u = SimpleNamespace(id=1, username="a", first_name="A")
        await c.call(u, "GET", "/api/wallet/"); await c.call(u, "GET", "/api/wallet/")
        await c.close()
    asyncio.run(go())
    assert sum(r.url.path == "/api/bot/auth/" for r in calls) == 1  # token cached


def test_client_maps_errors_and_network_failure():
    def handler(req):
        if req.url.path == "/net":
            raise httpx.ConnectError("down")
        return httpx.Response(409, json={"error": {"code": "invalid_state", "message": "nope"}})

    async def go():
        c = _client(handler)
        with pytest.raises(ApiError) as e1:
            await c._request("GET", "/x")
        with pytest.raises(ApiError) as e2:
            await c._request("GET", "/net")
        await c.close()
        return e1.value, e2.value
    a, b = asyncio.run(go())
    assert (a.code, a.status) == ("invalid_state", 409) and b.code == "network"


def test_settings_cache_short_lived():
    n = {"c": 0}

    def handler(req):
        n["c"] += 1
        return httpx.Response(200, json=S)

    async def go():
        c = _client(handler)
        await c.public_settings(); await c.public_settings(); await c.close()
    asyncio.run(go())
    assert n["c"] == 1


def test_keyboards_build():
    from bot.keyboards import main as kb
    r = kb.reply_menu("https://example.com")
    assert [b.text for b in r.keyboard[0]][0].endswith(kb.B_MENU) and r.keyboard[0][1].web_app
    assert len(kb.reply_menu("").keyboard[0]) == 1  # no http web app fallback
    h = kb.home_kb("https://example.com", "https://t.me/ch")
    flat = [b for row in h.inline_keyboard for b in row]
    assert {"nav:stars", "nav:premium", "nav:gift", "topup", "nav:profile", "orders", "nav:help"} <= {b.callback_data for b in flat}
    assert any(b.web_app for b in flat) and any(b.url == "https://t.me/ch" for b in flat)
    assert h.inline_keyboard[0][0].style == "success"
    assert not any(b.web_app for row in kb.home_kb("", None).inline_keyboard for b in row)
    p = kb.pay_kb("abc")
    assert p.inline_keyboard[0][0].callback_data == "paychk:abc" and p.inline_keyboard[1][0].callback_data == "cancel_dep:abc"
    a = kb.amounts_kb(10_000, 200_000)
    assert [b.callback_data for b in a.inline_keyboard[0]] == ["amt:10000", "amt:25000"]
    assert "amt:250000" not in {b.callback_data for row in a.inline_keyboard for b in row}  # above max


def test_shop_keyboards_and_texts():
    from bot.keyboards import shop as skb
    pk = [{"quantity": 50, "price": 9500}, {"quantity": 100, "price": 19000}, {"quantity": 250, "price": 47500}]
    kbm = skb.packages_kb(pk)
    flat = [b.callback_data for r in kbm.inline_keyboard for b in r]
    assert "qty:50" in flat and "nav:stars" in flat
    assert "9 500 so'm" in kbm.inline_keyboard[0][0].text and len(kbm.inline_keyboard[1]) == 1  # odd one full width
    m = skb.months_kb([{"months": 1, "price": None}, {"months": 3, "price": 154875}, {"months": 12, "price": 375000}])
    texts_ = [b.text for r in m.inline_keyboard for b in r]
    assert any("tez orada" in t for t in texts_) and any("1 yil" in t for t in texts_)
    assert [b.callback_data for b in skb.confirm_kb(True).inline_keyboard[0]] == ["order:yes", "cancel"]
    assert skb.confirm_kb(False).inline_keyboard[0][0].callback_data == "topup"
    assert skb.recipient_kb().inline_keyboard[0][0].callback_data == "rcpt:self"
    assert texts.order_title({"kind": "stars", "quantity": 500}) == "500 Stars"
    assert "tasdiqlab bo'lmadi" in texts.recipient_line({"state": "unverified", "username": "bob_user", "display_name": ""})


def test_home_text_escapes_user_input():
    from types import SimpleNamespace
    u = SimpleNamespace(username=None, first_name="<b>x</b>", id=7)
    t = texts.home_text(u, 512, {"stars_unit_price": 190, "premium_3m_price": 154875})
    assert "&lt;b&gt;x&lt;/b&gt;" in t and "512 so'm" in t and "<blockquote>" in t and "154 875" in t


def test_all_routers_wire_together():
    import os
    os.environ.update(BOT_TOKEN="1:x", BOT_API_SECRET="s", ADMIN_TELEGRAM_ID="999")
    from aiogram import Dispatcher
    from bot.config import load_config
    from bot.handlers import admin, common, shop, wallet
    cfg = load_config(); api = ApiClient(cfg.backend_url, cfg.bot_api_secret)
    Dispatcher().include_routers(common.setup(cfg, api), admin.setup(cfg, api), wallet.setup(cfg, api), shop.setup(cfg, api))


def test_admin_amount_parser():
    from bot.handlers.admin import _parse_amount
    assert _parse_amount("50000") == 50_000
    assert _parse_amount("50 000 so'm") == 50_000
    assert _parse_amount("-5000") == -5_000
    assert _parse_amount("+1 000") == 1_000
    for bad in ("", "abc", "0", "12.5", "100000001"):
        assert _parse_amount(bad) is None


def test_order_card_and_top_text():
    from bot.services import texts
    o = {"kind": "stars", "quantity": 50, "months": None, "gift_name": None, "recipient_username": "ozbek_manku",
         "total_price": 10250, "status": "processing"}
    assert "qabul qilindi" in texts.order_card(o) and "Jarayonda" in texts.order_card(o)
    done = texts.order_card({**o, "status": "completed"})
    assert "muvaffaqiyatli bajarildi" in done and "Muvaffaqiyatli" in done and "kuting" not in done
    empty = texts.top_text({"top": [], "me": None})
    assert "Bo'sh o'rin" in empty and "🥇" in empty and "🥉" in empty and "reytingda yo'q" in empty
    t = texts.top_text({"top": [{"rank": 1, "name": "Ali", "spent": 10250, "orders": 1, "stars": 50, "me": False}],
                        "me": {"rank": 12, "name": "Men", "spent": 500, "orders": 1, "stars": 0, "me": True}})
    assert "🥇" in t and "Ali" in t and "10 250" in t and "<b>#12</b>" in t and "<blockquote>" in t
    first = texts.top_text({"top": [{"rank": 1, "name": "Ali", "spent": 10250, "orders": 1, "stars": 50, "me": True}],
                            "me": {"rank": 1}, "totals": {"buyers": 1, "orders": 1, "spent": 10250, "stars": 50}})
    assert "1-o'rindasiz" in first and "Aylanma" in first


def test_every_emoji_in_bot_messages_is_a_theme_slot():
    """Rule: no plain emoji in bot/backend message code; every icon goes through a /theme slot (premium-ready)."""
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[1]
    emoji = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55\u2705\u274C]")
    files = [*root.joinpath("bot").rglob("*.py"),
             *[p for d in ("notifications", "payments", "orders", "suppliers", "dashboard", "leaderboard", "users")
               for p in root.joinpath("backend", "apps", d).rglob("*.py")]]
    bad = []
    for p in files:
        if p.name == "theme.py" or "migrations" in p.parts:
            continue
        legacy = False  # LEGACY = {...}: texts of old reply-keyboard buttons, matched literally on purpose
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            legacy = legacy or line.startswith("LEGACY")
            if emoji.search(line) and not legacy and not line.lstrip().startswith(("#", "\"\"\"")):
                bad.append(f"{p.relative_to(root)}:{i}")
            if legacy and line.rstrip().endswith("}"):
                legacy = False
    assert not bad, "plain emoji outside the theme (add a slot in both theme.py files and use E(...)): " + ", ".join(bad)

def test_client_knows_who_shared_a_phone():
    phones = {}

    def handler(req):
        body = json.loads(req.content or b"{}")
        if "phone" in body:
            phones[body["telegram_id"]] = body["phone"]
        return httpx.Response(200, json={"token": "T", "profile": {"phone": phones.get(body.get("telegram_id"), "")}})

    async def go():
        c = _client(handler); u = SimpleNamespace(id=5, username="", first_name="B")
        assert await c.has_phone(u) is False
        await c.save_phone(u, "+998901234567")
        assert await c.has_phone(u) is True
        await c.close()
    asyncio.run(go())


def test_start_with_ref_sends_the_code_and_caches_the_token():
    calls = []

    def handler(req):
        calls.append(req)
        if req.url.path == "/api/bot/auth/":
            return httpx.Response(200, json={"token": "T9"})
        assert req.headers["authorization"] == "Bearer T9"
        return httpx.Response(200, json={"goal": 3})

    async def go():
        c = _client(handler); u = SimpleNamespace(id=4, username="d", first_name="D")
        await c.start_with_ref(u, "ref_1")
        await c.call(u, "GET", "/api/user/referrals/")
        await c.close()
    asyncio.run(go())
    assert json.loads(calls[0].content)["ref"] == "ref_1" and len(calls) == 2


def test_referral_text_escapes_names_and_shows_progress():
    t = texts.referral_text({"goal": 3, "progress": 2, "invited": 4, "rewards_sent": 1, "rewards_pending": 0,
                             "friends": [{"name": "<b>x", "qualified": True}]}, "https://t.me/b?start=ref_1")
    assert "2/3" in t and "&lt;b&gt;x" in t and "https://t.me/b?start=ref_1" in t and "gift yoki Stars" in t

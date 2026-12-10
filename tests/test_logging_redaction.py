import logging
from apps.dashboard.logging_filters import RedactFilter, redact


def test_redacts_bot_token_card_and_bearer():
    t = redact("url https://api.telegram.org/bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/send card 9860 1234 1234 1234 "
               "also 9860123412341234 hdr Authorization: Bearer abc.def:ghi")
    assert "AAHdq" not in t and "9860" not in t and "abc.def" not in t
    assert "[BOT_TOKEN]" in t and t.count("[CARD]") == 2


def test_filter_masks_formatted_args(caplog):
    f = RedactFilter()
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "card %s", ("9860123412341234",), None)
    f.filter(rec)
    assert rec.getMessage() == "card [CARD]"


def test_innocent_numbers_untouched():
    assert redact("order 154875 UZS qty 100 id 42") == "order 154875 UZS qty 100 id 42"

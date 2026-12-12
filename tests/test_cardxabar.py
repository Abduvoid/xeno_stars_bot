from types import SimpleNamespace

from apps.payments.management.commands.run_cardxabar import is_from_bot


def msg(**kw):
    base = dict(out=False, fwd_from=None, sender_id=42, chat_id=42, message="Perevod na kartu")
    return SimpleNamespace(**{**base, **kw})


def test_only_the_bots_own_messages_are_trusted():
    assert is_from_bot(msg(), 42)
    assert not is_from_bot(msg(sender_id=7, chat_id=7), 42)   # someone else, whatever their display name
    assert not is_from_bot(msg(fwd_from=object()), 42)        # forwarded text
    assert not is_from_bot(msg(out=True), 42)                 # typed by the owner
    assert not is_from_bot(msg(chat_id=99), 42)               # the bot speaking in a group
    assert not is_from_bot(msg(message=""), 42)

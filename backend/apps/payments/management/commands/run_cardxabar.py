"""Reads the card notifications @CardXabarBot sends to the owner's Telegram and feeds them to the payment matcher.

Why a user session and not a phone forwarder: the sender is checked by Telegram user id, so nobody can fake a
payment by naming themselves "CardXabar", and no public URL or phone is involved.

The session file (starly/secrets/cardxabar.session) gives full access to that Telegram account: it stays on this
machine, is git-ignored and must never be copied or sent anywhere. Only messages from the bot are read.

    python manage.py run_cardxabar --login   # once, in a visible window: phone number, code, 2FA password
    python manage.py run_cardxabar           # listens
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.payments import services

log = logging.getLogger(__name__)
BOT = "CardXabarBot"
BOT_ID = 915326936  # pinned: if the username ever points to another account, nothing is credited
SENDER = "cardxabar"  # must be listed in SMS_SENDERS
CATCH_UP = timedelta(minutes=10)  # after a restart, only very recent messages: older ones could pay a newer request
SESSION = settings.BASE_DIR.parent / "secrets" / "cardxabar"


def ingest(message) -> str:
    """One CardXabar message -> the matcher. Repeats of the same message or bank operation are ignored there."""
    close_old_connections()
    row = services.ingest_sms(SENDER, message.message or "", f"tg{message.id}")
    return row.status if row else "duplicate"


def is_from_bot(message, bot_id: int) -> bool:
    return (not message.out and message.fwd_from is None and message.sender_id == bot_id
            and message.chat_id == bot_id and bool(message.message))


class Command(BaseCommand):
    help = "Listen to @CardXabarBot notifications and credit matching deposits."

    def add_arguments(self, parser):
        parser.add_argument("--login", action="store_true", help="sign in to Telegram (interactive, once)")

    def handle(self, *args, login=False, **options):
        api_id, api_hash = os.environ.get("TG_API_ID", "").strip(), os.environ.get("TG_API_HASH", "").strip()
        if not api_id.isdigit() or not api_hash:
            raise CommandError("TG_API_ID / TG_API_HASH are not set in .env")
        if SENDER not in settings.SMS_SENDERS:
            raise CommandError(f"add '{SENDER}' to SMS_SENDERS in .env")
        SESSION.parent.mkdir(exist_ok=True)
        asyncio.run(self._run(int(api_id), api_hash, login))

    async def _run(self, api_id, api_hash, login):
        from telethon import TelegramClient, events

        client = TelegramClient(str(SESSION), api_id, api_hash)
        if login:
            await client.start()  # asks for the phone, the code and the 2FA password in this window
        else:
            await client.connect()
            if not await client.is_user_authorized():
                raise CommandError("not signed in: run 'python manage.py run_cardxabar --login' first")
        try:
            bot = await client.get_entity(BOT)
            if bot.id != BOT_ID or not getattr(bot, "bot", False):
                raise CommandError(f"@{BOT} is not the expected bot account: refusing to trust it")
            self.stdout.write(f"listening to @{BOT} (id {bot.id})")
            if login:
                last = await client.get_messages(bot, limit=1)
                self.stdout.write("Signed in. CardXabar chat found." if last else
                                  "Signed in, but there is no message from CardXabar yet: connect your card to the bot.")
                return

            async def take(message):
                if is_from_bot(message, bot.id):
                    status = await sync_to_async(ingest)(message)
                    log.warning("cardxabar message %s: %s", message.id, status)

            client.add_event_handler(lambda e: take(e.message), events.NewMessage(chats=bot.id, incoming=True))
            since = datetime.now(timezone.utc) - CATCH_UP
            for message in reversed(await client.get_messages(bot, limit=20)):
                if message.date >= since:
                    await take(message)
            await client.run_until_disconnected()
        finally:
            await client.disconnect()

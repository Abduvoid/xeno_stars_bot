from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    telegram_id = models.BigIntegerField(unique=True, null=True, blank=True)
    tg_username = models.CharField(max_length=64, blank=True)
    photo_url = models.URLField(blank=True)
    is_blocked = models.BooleanField(default=False)
    phone = models.CharField(max_length=20, blank=True)  # set only from the bot's "share my contact" button
    # Set once, only when the account is created through someone's invite link.
    referred_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="referrals")
    # When this (invited) user's first order completed: from then on they count for whoever invited them.
    referral_qualified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.tg_username or self.username} ({self.telegram_id})"


class ReferralReward(models.Model):
    """One gift for every REFERRAL_GOAL invited friends who bought something. (user, number) makes it idempotent."""

    class Status(models.TextChoices):
        PENDING = "pending"
        SENDING = "sending"   # claimed by a sender; if it stays here the outcome is unknown
        WAITING = "waiting"   # nothing was sent (e.g. the bot lacks Stars): safe to try again
        SENT = "sent"         # Telegram answered ok to sendGift
        MANUAL = "manual"     # refused or outcome unknown: the admin decides, never retried automatically

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="referral_rewards")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    gift_ref = models.CharField(max_length=64, blank=True)
    star_count = models.PositiveIntegerField(null=True, blank=True)
    cost_price = models.BigIntegerField(null=True, blank=True)  # so'm, see orders.costs
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["user", "number"], name="referral_reward_once")]

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    telegram_id = models.BigIntegerField(unique=True, null=True, blank=True)
    tg_username = models.CharField(max_length=64, blank=True)
    photo_url = models.URLField(blank=True)
    is_blocked = models.BooleanField(default=False)
    phone = models.CharField(max_length=20, blank=True)  # set only from the bot's "share my contact" button

    def __str__(self):
        return f"{self.tg_username or self.username} ({self.telegram_id})"

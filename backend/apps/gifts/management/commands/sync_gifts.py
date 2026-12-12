from django.core.management.base import BaseCommand

from apps.gifts import catalog


class Command(BaseCommand):
    help = "Load the gifts Telegram currently sells into the catalogue."

    def handle(self, *args, **opts):
        self.stdout.write(str(catalog.sync()))

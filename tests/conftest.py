import hashlib, hmac, json, time
from urllib.parse import urlencode

import pytest
from rest_framework.test import APIClient

from apps.cards.models import BankCard
from apps.users.auth import issue_token
from apps.users.models import User

BOT_TOKEN = "123456:TEST-TOKEN"


def make_init_data(tg_user, auth_date=None, token=BOT_TOKEN, tamper=False):
    fields = {"auth_date": str(auth_date or int(time.time())), "query_id": "AAH", "user": json.dumps(tg_user)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if tamper:
        fields["user"] = json.dumps({**tg_user, "id": 1})
    return urlencode(fields)


def client_for(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_token(user)}")
    return c


@pytest.fixture
def user(db):
    return User.objects.create(username="tg_1", telegram_id=1, tg_username="alice")


@pytest.fixture
def other(db):
    return User.objects.create(username="tg_2", telegram_id=2, tg_username="bob")


@pytest.fixture
def staff(db):
    return User.objects.create(username="tg_3", telegram_id=3, is_staff=True)


@pytest.fixture
def superadmin(db):
    return User.objects.create(username="tg_999", telegram_id=999, is_staff=True, is_superuser=True)


@pytest.fixture
def card(db):
    return BankCard.objects.create(name="Main", bank_name="Humo", card_number="9860123412341234",
                                   holder_name="A B", is_default=True)


@pytest.fixture
def png():
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile("r.png", b"\x89PNG\r\n\x1a\n" + b"0" * 100, content_type="image/png")


# ---------------- Stage 4 helpers ----------------
@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """No test may reach Telegram or a broker. Recipients resolve as 'verified'; outbox delivery is explicit."""
    from apps.notifications import services as nsvc, telegram
    from apps.orders import services as osvc
    from apps.users import recipients

    monkeypatch.setattr(nsvc, "_kick", lambda i: None)
    monkeypatch.setattr(osvc, "dispatch", lambda i: None)
    monkeypatch.setattr(telegram, "call_api", lambda m, p: {"type": "private", "first_name": "Tester"})
    monkeypatch.setattr(recipients, "_tme_lookup", lambda u: ("", ""))  # no real HTTP in tests
    from django.conf import settings
    monkeypatch.setattr(settings, "FRAGMENTAPI_UZ_KEY", "")
    monkeypatch.setattr(settings, "TGSUPERSTARS_API_KEY", "")  # a real key in .env must never be used by tests
    monkeypatch.setattr(settings, "TGSUPERSTARS_WEBHOOK_SECRET", "")
    from django.core.cache import cache
    cache.clear()
    return recipients


@pytest.fixture
def funded(user):
    from apps.wallet import services as w
    from apps.wallet.models import WalletTransaction
    w.credit(user, 1_000_000, WalletTransaction.Type.DEPOSIT, "seed")
    return user


@pytest.fixture
def gift(db):
    from apps.gifts.models import Gift
    return Gift.objects.create(name="Teddy", price=40_000, category="toys", supplier_ref="g1")


class FakeSupplier:
    def __init__(self, submit=None, check=None):
        self.submit_results, self.check_results = list(submit or []), list(check or [])
        self.submits = self.checks = 0

    @staticmethod
    def _next(items):
        v = items.pop(0) if len(items) > 1 else items[0]
        if isinstance(v, Exception):
            raise v
        return v

    def submit(self, req):
        self.submits += 1
        return self._next(self.submit_results)

    def check(self, req):
        self.checks += 1
        return self._next(self.check_results)


@pytest.fixture
def use_supplier(monkeypatch):
    from apps.suppliers import registry
    from apps.suppliers.models import Supplier

    def _use(fake):
        row, _ = Supplier.objects.get_or_create(slug="fake", defaults={"name": "Fake", "kind": "http"})
        monkeypatch.setattr(registry, "get_supplier", lambda order: (row, fake))
        return fake
    return _use


# ---- TEST-ONLY adapter: exercises the callback framework. It is NOT a supplier integration. ----
import hashlib, hmac, json as _json

TEST_SECRET = b"test-only-secret"


class CallbackTestAdapter:
    def __init__(self):
        self.balance = None

    def submit(self, req):
        from apps.suppliers.base import SupplierResult
        return SupplierResult("pending", "T-1")

    def check(self, req):
        from apps.suppliers.base import SupplierResult
        return SupplierResult("not_found")

    def parse_callback(self, headers, body):
        from apps.suppliers.base import SupplierAuthError, SupplierResult
        sig = headers.get("X-Test-Sig", "")
        if not hmac.compare_digest(sig, hmac.new(TEST_SECRET, body, hashlib.sha256).hexdigest()):
            raise SupplierAuthError()
        d = _json.loads(body)
        return d["request_id"], SupplierResult(d["status"], d.get("order_id", ""), d.get("message", ""))

    def get_balance(self):
        if isinstance(self.balance, Exception):
            raise self.balance
        return self.balance


def sign(body: bytes) -> str:
    return hmac.new(TEST_SECRET, body, hashlib.sha256).hexdigest()


@pytest.fixture
def cb_supplier(db, monkeypatch):
    from apps.suppliers import registry
    from apps.suppliers.models import Supplier
    Supplier.objects.create(name="CB", slug="cb", kind="cbtest", priority=1)
    adapter = CallbackTestAdapter()
    monkeypatch.setitem(registry.ADAPTERS, "cbtest", lambda: adapter)
    return adapter

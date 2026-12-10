"""Real parallelism against real row locks. Skipped on SQLite (it ignores select_for_update); run with
TEST_DATABASE_URL=postgres://... to execute. Each worker thread uses its own DB connection."""
import threading
import time

import pytest
from django.db import connection, connections

from apps.orders import services as osvc
from apps.orders.models import Order
from apps.payments import services as pay
from apps.payments.models import Deposit
from apps.suppliers.base import SupplierResult
from apps.wallet import services as w
from apps.wallet.errors import InsufficientFunds, InvalidState
from apps.wallet.models import Wallet, WalletTransaction
from conftest import FakeSupplier

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="needs PostgreSQL row locks"),
]
T = WalletTransaction.Type


@pytest.fixture(autouse=True)
def _reseed_settings(db):
    """transaction=True tests truncate tables, wiping the rows the seed migration created."""
    import importlib
    from apps.dashboard import store
    seed = importlib.import_module("apps.dashboard.migrations.0003_seed_settings").SEED
    for k, v in seed.items():
        store.set_int(k, v)


def run_parallel(n, fn):
    barrier, out = threading.Barrier(n), [None] * n

    def work(i):
        try:
            barrier.wait(timeout=15)
            out[i] = ("ok", fn(i))
        except Exception as e:  # collected and asserted on by the tests
            out[i] = ("err", e)
        finally:
            connections.close_all()
    ts = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    [t.start() for t in ts]; [t.join(60) for t in ts]
    return out


def ok(out): return [r[1] for r in out if r[0] == "ok"]
def errs(out): return [r[1] for r in out if r[0] == "err"]
def balance(u): return Wallet.objects.get(user=u).balance


def test_no_double_spend_under_parallel_debits(user):
    w.credit(user, 1000, T.DEPOSIT, "seed")
    out = run_parallel(20, lambda i: w.debit(user, 100, T.PURCHASE, f"spend-{i}"))
    assert len(ok(out)) == 10 and len(errs(out)) == 10 and all(isinstance(e, InsufficientFunds) for e in errs(out))
    assert balance(user) == 0
    assert sum(t.amount for t in WalletTransaction.objects.filter(wallet__user=user)) == 0  # ledger == balance


def test_same_idempotency_key_credits_once(user):
    out = run_parallel(12, lambda i: w.credit(user, 500, T.DEPOSIT, "one-key"))
    assert not errs(out) and sum(1 for tx, created in ok(out) if created) == 1
    assert balance(user) == 500 and WalletTransaction.objects.count() == 1


def test_parallel_deposit_approval_credits_once(user, staff, card):
    d = Deposit.objects.create(user=user, card=card, amount=50_000, status=Deposit.Status.UNDER_REVIEW)
    out = run_parallel(10, lambda i: pay.approve_deposit(staff, d.public_id))
    assert not errs(out) and sum(1 for _, created in ok(out) if created) == 1
    assert balance(user) == 50_000 and WalletTransaction.objects.filter(tx_type="deposit").count() == 1


def test_parallel_approve_and_reject_end_consistent(user, staff, card):
    d = Deposit.objects.create(user=user, card=card, amount=50_000, status=Deposit.Status.UNDER_REVIEW)
    fns = [lambda: pay.approve_deposit(staff, d.public_id), lambda: pay.reject_deposit(staff, d.public_id, "no")]
    out = run_parallel(8, lambda i: fns[i % 2]())
    d.refresh_from_db()
    credited = WalletTransaction.objects.filter(tx_type="deposit").count()
    assert (d.status == "approved" and credited == 1) or (d.status == "rejected" and credited == 0)


def test_parallel_duplicate_order_requests_create_one_order_and_one_debit(funded):
    out = run_parallel(10, lambda i: osvc.create_order(funded, "stars", "bob_user", "same-order-key", quantity=100))
    assert not errs(out), errs(out)
    assert len({o.pk for o, _ in ok(out)}) == 1 and sum(1 for _, c in ok(out) if c) == 1
    assert Order.objects.count() == 1 and balance(funded) == 1_000_000 - 19_000
    assert WalletTransaction.objects.filter(tx_type="purchase").count() == 1


def test_parallel_different_orders_cannot_overspend(user):
    w.credit(user, 50_000, T.DEPOSIT, "seed")  # affords exactly two 100-star orders (19_000 each)
    out = run_parallel(8, lambda i: osvc.create_order(user, "stars", "bob_user", f"order-key-{i:04d}", quantity=100))
    assert len(ok(out)) == 2 and all(isinstance(e, InsufficientFunds) for e in errs(out))
    assert Order.objects.count() == 2 and balance(user) == 50_000 - 38_000


def test_supplier_called_once_for_parallel_workers(funded, use_supplier):
    class Slow(FakeSupplier):
        def submit(self, req):
            time.sleep(0.4)  # widen the race window
            return super().submit(req)
    fake = use_supplier(Slow(submit=[SupplierResult("delivered", "S-1")]))
    o, _ = osvc.create_order(funded, "stars", "bob_user", "lease-key-0001", quantity=100)
    out = run_parallel(6, lambda i: osvc.process_order(o.pk))
    assert not errs(out) and sorted(ok(out)).count("completed") == 1 and fake.submits == 1
    o.refresh_from_db()
    assert o.status == "completed"


def test_complete_vs_refund_race_never_does_both(funded, staff):
    o, _ = osvc.create_order(funded, "stars", "bob_user", "race-key-00001", quantity=100)
    osvc.process_order(o.pk)  # -> manual_processing
    fns = [lambda: osvc.complete_manual(staff, o.pk, "ref-1"), lambda: osvc.fail_order(staff, o.pk, "refund")]
    out = run_parallel(10, lambda i: fns[i % 2]())
    o.refresh_from_db()
    refunds = WalletTransaction.objects.filter(tx_type="refund").count()
    assert (o.status == "completed" and refunds == 0 and balance(funded) == 1_000_000 - 19_000) or \
           (o.status == "failed" and refunds == 1 and balance(funded) == 1_000_000)
    assert all(isinstance(e, InvalidState) for e in errs(out))


def test_parallel_refund_requests_refund_once(funded, staff):
    o, _ = osvc.create_order(funded, "stars", "bob_user", "refund-key-0001", quantity=100)
    osvc.process_order(o.pk)
    out = run_parallel(10, lambda i: osvc.fail_order(staff, o.pk, "again"))
    assert not errs(out) and WalletTransaction.objects.filter(tx_type="refund").count() == 1
    assert balance(funded) == 1_000_000

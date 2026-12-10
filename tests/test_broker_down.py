"""A dead Redis must not hang a web request: enqueueing fails fast and the sweepers re-drive the work later.
Found in a live run: approving a deposit blocked ~30 s (Celery result-backend retries) and the proxy dropped it."""
import time

import pytest

from apps.notifications import services as nsvc
from apps.orders import services as osvc

DEAD_BROKER = "redis://127.0.0.1:1/0"  # nothing listens on port 1


@pytest.fixture
def dead_broker():
    from config.celery import app
    old = app.conf.broker_url
    app.conf.broker_url = DEAD_BROKER
    app.pool.force_close_all()
    yield
    app.conf.broker_url = old
    app.pool.force_close_all()


@pytest.mark.parametrize("enqueue", ["notification", "order"])
def test_enqueue_with_dead_broker_returns_fast(dead_broker, enqueue, caplog):
    # conftest replaces these with no-ops; use the real implementations here
    from importlib import reload
    real = reload(nsvc)._kick if enqueue == "notification" else reload(osvc).dispatch
    t0 = time.monotonic()
    real(123456)  # must swallow the broker error
    assert time.monotonic() - t0 < 8
    assert "sweeper will retry" in caplog.text


def test_celery_has_no_result_backend():
    from config.celery import app
    assert app.conf.task_ignore_result is True
    assert not app.conf.result_backend

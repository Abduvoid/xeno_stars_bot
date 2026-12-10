from celery import shared_task

from . import callbacks


@shared_task
def check_supplier_balances_task():
    return callbacks.check_balances()

from celery import shared_task

from . import services


@shared_task
def expire_deposits_task():
    return services.expire_stale()

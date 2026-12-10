from celery import shared_task

from . import services


@shared_task
def deliver_notification_task(notification_id):
    return services.deliver(notification_id)


@shared_task
def sweep_notifications_task():
    return services.sweep()

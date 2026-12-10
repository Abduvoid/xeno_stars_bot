from celery import shared_task

from . import services


@shared_task
def process_order_task(order_id):
    return services.process_order(order_id)


@shared_task
def sweep_orders_task():
    return services.sweep_orders()

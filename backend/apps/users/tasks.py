from celery import shared_task

from . import referrals


@shared_task
def sweep_referral_rewards_task():
    return referrals.sweep()

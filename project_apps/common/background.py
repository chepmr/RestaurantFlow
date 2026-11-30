import logging

from django.db import transaction
from kombu.exceptions import OperationalError

logger = logging.getLogger(__name__)


def enqueue_on_commit(task, *args):
    """
    Queues a Celery task once the current transaction commits, so the worker
    finds the saved rows. The queued work is only a notification, so when the
    broker cannot be reached the error is logged and the request still succeeds.
    """

    def enqueue():
        try:
            task.delay(*args)
        except OperationalError:
            logger.exception('Could not queue %s%s', task.name, args)

    transaction.on_commit(enqueue)

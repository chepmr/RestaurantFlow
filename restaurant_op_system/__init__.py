# Loads the Celery app whenever Django starts, so @shared_task functions bind to it.
from restaurant_op_system.celery import app as celery_app

__all__ = ('celery_app',)

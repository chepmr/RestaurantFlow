import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'restaurant_op_system.settings')

app = Celery('restaurant_op_system')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

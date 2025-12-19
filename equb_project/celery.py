# celery.py - Simplified version
from celery import Celery
import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'equb_project.settings')

app = Celery('equb_project')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.conf.task_default_queue = 'default'

app.autodiscover_tasks()
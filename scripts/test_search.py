import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','equb_project.settings')
import django
django.setup()
from django.test import Client

client = Client()

response = client.get('/api/users/search/?q=use', HTTP_HOST='127.0.0.1')
print('Status:', response.status_code)
try:
    print('JSON:', response.json())
except Exception:
    print('Text:', response.content)

import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','equb_project.settings')
import django
django.setup()
from django.test import Client
import json

client = Client()

# POST data
payload = {
    'full_name': 'Test User',
}

response = client.post('/api/users/create/', data=json.dumps(payload), content_type='application/json', HTTP_HOST='127.0.0.1')

print('Status:', response.status_code)
try:
    print('JSON:', response.json())
except Exception as e:
    print('Response text:', response.content)

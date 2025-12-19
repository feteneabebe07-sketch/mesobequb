import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','equb_project.settings')
import django
django.setup()
from django.test import Client
import json

# Set HTTP_HOST for requests
client = Client()

# Create a user using view to ensure we have an ID
payload = {'full_name': 'Add Member Test User', 'password': '1234'}
resp_create = client.post('/api/users/create/', data=json.dumps(payload), content_type='application/json', HTTP_HOST='127.0.0.1')
print('Create user status:', resp_create.status_code)
print('Create user json:', resp_create.json())
user_id = resp_create.json().get('user_id')

# Get an equb
resp_equbs = client.get('/api/equbs/', HTTP_HOST='127.0.0.1')
print('Equbs status:', resp_equbs.status_code)
try:
    equbs = resp_equbs.json()
except Exception:
    print('Equbs text:', resp_equbs.content)
    sys.exit(1)

if equbs and isinstance(equbs, dict) and equbs.get('equbs'):
    equb_id = equbs['equbs'][0]['id']
else:
    print('No equbs found; abort')
    sys.exit(1)

# Now add member to equb
payload = {'user_ids': [user_id]}
resp_add = client.post(f'/api/equbs/{equb_id}/add-member/', data=json.dumps(payload), content_type='application/json', HTTP_HOST='127.0.0.1')
print('Add member status:', resp_add.status_code)
try:
    print('Add member json:', resp_add.json())
except Exception:
    print('Add member text:', resp_add.content)

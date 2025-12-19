import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'equb_project.settings')
import django
django.setup()
from django.urls import resolve, Resolver404
import sys

try:
    match = resolve('/api/users/create/')
    print('Resolved:', match.view_name, match.args, match.kwargs)
except Resolver404:
    print('Resolver404')
    sys.exit(1)

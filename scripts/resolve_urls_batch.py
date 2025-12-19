import os
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','equb_project.settings')
import django
django.setup()
from django.urls import resolve, Resolver404

paths = ['/api/users/search/','/api/users/create/','/api/users/123/']

for p in paths:
    try:
        match = resolve(p)
        print(p, '=>', match.view_name)
    except Resolver404:
        print(p, '=> Resolver404')

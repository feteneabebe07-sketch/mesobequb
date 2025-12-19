import os
import sys
import traceback

# Add your project to the path
project_home = '/home/mesobequb/mesobequb'
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Add virtualenv site-packages to path
venv_path = '/home/mesobequb/virtualenv/mesobequb/3.12/lib/python3.12/site-packages'
if venv_path not in sys.path:
    sys.path.insert(0, venv_path)

# Set Django settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'equb_project.settings')

# Define application
def application(environ, start_response):
    try:
        from django.core.wsgi import get_wsgi_application
        django_app = get_wsgi_application()
        return django_app(environ, start_response)
    except Exception as e:
        # Show detailed error
        start_response('500 Error', [('Content-Type', 'text/plain')])
        error_msg = f"""Django Application Failed to Start

Error Type: {type(e).__name__}
Error Message: {str(e)}

Python Path:
{chr(10).join(sys.path)}

Traceback:
{traceback.format_exc()}
"""
        return [error_msg.encode('utf-8')]
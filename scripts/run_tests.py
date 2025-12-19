# scripts/run_tests.py
#!/usr/bin/env python
import os
import django
from django.core.management import execute_from_command_line

# Setup Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'equb_project.settings')
django.setup()

def run_tests():
    # Populate sample data
    from django.core.management import call_command
    call_command('populate_sample_data')
    
    # Run tests
    from django.test.utils import get_runner
    from django.conf import settings
    
    TestRunner = get_runner(settings)
    test_runner = TestRunner()
    failures = test_runner.run_tests(['equb.tests.test_equb_functionality'])
    
    return failures

if __name__ == '__main__':
    failures = run_tests()
    exit(failures)
import os
import sys
import django

# Setup Django
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'equb_project.settings')
django.setup()

from equb_app.models import AdminUser
from django.contrib.auth.hashers import make_password

try:
    # Check if admin exists by email
    admin_email = 'Admin@mesobequb.com'
    
    if not AdminUser.objects.filter(email=admin_email).exists():
        # Create the admin user
        admin = AdminUser.objects.create(
            email=admin_email,
            password=make_password('Password123!'),  # CHANGE THIS!
            full_name='System Administrator',  # Required field
            phone_number='+251923456789',  # Optional, but include it
            is_staff=True,
            is_superuser=True,
            is_active=True,
        )
        print(f"✅ Admin user created successfully!")
        print(f"   Email: {admin_email}")
        print(f"   Full Name: System Administrator")
        print(f"   ID: {admin.id}")
    else:
        print(f"⚠️  Admin user with email {admin_email} already exists")
        
except Exception as e:
    print(f"❌ Error creating admin: {e}")
    import traceback
    traceback.print_exc()
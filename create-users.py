import os
import django
import uuid

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "equb_project.settings")
django.setup()

from equb_app.models import User   # update if needed


def create_users():
    for i in range(1, 11):
        user = User(
            id=uuid.uuid4().hex,   # 32-char UUID hex
            email=f'user{i}@example.com',
            full_name=f'User {i}',
            is_verified=True,
            user_zone='Addis Ababa',
        )
        
        \
        
        user.save()
        print(f'Successfully created user: {user.email}')


if __name__ == '__main__':
    create_users()

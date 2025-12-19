import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "equb_project.settings")
django.setup()

from equb_app.models import Membership, Equb, User
from django.utils.crypto import get_random_string

EQUb_ID = 4
equb = Equb.objects.get(id=EQUb_ID)
users = User.objects.order_by('id')[:3]

created_count = 0
existing_members = set(Membership.objects.filter(equb=equb).values_list('user_id', flat=True))

for user in users:
    if user.id in existing_members:
        print("Skipping", user.full_name, "- already a member")
        continue

    membership = Membership.objects.create(
        user=user,
        equb=equb,
        status='active',
        participant_code=get_random_string(8),
    )

    print("Added", user.full_name, "with code", membership.participant_code)
    created_count += 1

print("Done! Created", created_count, "memberships.")

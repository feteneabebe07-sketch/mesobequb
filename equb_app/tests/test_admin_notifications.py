from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from equb_app.models import Notification

User = get_user_model()

class AdminNotificationTests(TestCase):
    def setUp(self):
        # Create superuser for admin login
        self.admin_user = User.objects.create_superuser(
            email='admin@example.com',
            full_name='Admin User',
            password='admin123'
        )
        self.client = Client()
        self.client.login(email='admin@example.com', password='admin123')

        # Create a test user and notification
        self.user = User.objects.create_user(
            email='user@example.com',
            full_name='Test User',
            password='testpass123'
        )
        self.notification = Notification.objects.create(
            user=self.user,
            message="Test notification for admin",
            type="info",
            channel="app"
        )

    def test_admin_notification_list_view(self):
        """Test that notifications appear in the admin list view"""
        url = reverse('admin:equb_app_notification_changelist')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test notification for admin")

    def test_admin_notification_detail_view(self):
        """Test that notification detail page loads in admin"""
        url = reverse('admin:equb_app_notification_change', args=[self.notification.id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test notification for admin")

    def test_admin_notification_search(self):
        """Test searching notifications in admin"""
        url = reverse('admin:equb_app_notification_changelist')
        response = self.client.get(url, {'q': 'Test notification'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test notification for admin")

    def test_admin_notification_filter(self):
        """Test filtering notifications by type in admin"""
        url = reverse('admin:equb_app_notification_changelist')
        response = self.client.get(url, {'type__exact': 'info'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test notification for admin")

# equb_app/tests/test_notifications.py
import json
from unittest.mock import patch, MagicMock
from django.test import TestCase, override_settings
from django.utils import timezone
from datetime import timedelta
from equb_app.models import Notification, Equb, Cycle, Payment, Membership, User
from equb_app.services import NotificationService
from equb_app.tasks import (
    send_sms_notifications, send_payment_reminders, retry_failed_sms,
    send_bulk_notifications, cleanup_old_notifications
)
from django.contrib.auth import get_user_model

User = get_user_model()


class NotificationServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='test@example.com',
            full_name='Test User',
            password='testpass123',
            phone_number='+251911123456'
        )

    def test_create_app_notification(self):
        """Test creating an in-app notification"""
        notif = NotificationService.create(
            user=self.user,
            message="Test app notification",
            notif_type="info",
            channel="app"
        )

        self.assertEqual(notif.user, self.user)
        self.assertEqual(notif.message, "Test app notification")
        self.assertEqual(notif.type, "info")
        self.assertEqual(notif.channel, "app")
        self.assertIsNone(notif.sms_status)

    def test_create_sms_notification(self):
        """Test creating an SMS notification"""
        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "acknowledge": "success",
                "response": {"message_id": "test_msg_id"}
            }
            mock_get.return_value = mock_response

            notif = NotificationService.create(
                user=self.user,
                message="Test SMS notification",
                notif_type="alert",
                channel="sms"
            )

            self.assertEqual(notif.user, self.user)
            self.assertEqual(notif.message, "Test SMS notification")
            self.assertEqual(notif.type, "alert")
            self.assertEqual(notif.channel, "sms")
            self.assertEqual(notif.sms_status, "sent")
            self.assertEqual(notif.sms_message_id, "test_msg_id")

    def test_create_both_channels_notification(self):
        """Test creating a notification for both app and SMS"""
        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "acknowledge": "success",
                "response": {"message_id": "test_msg_id"}
            }
            mock_get.return_value = mock_response

            notif = NotificationService.create(
                user=self.user,
                message="Test both channels notification",
                notif_type="reminder",
                channel="both"
            )

            self.assertEqual(notif.channel, "both")
            self.assertEqual(notif.sms_status, "sent")

    @override_settings(AFROAPI_KEY='test_key', AFROMESSAGE_SENDER='TEST')
    def test_send_sms_success(self):
        """Test successful SMS sending"""
        notif = Notification.objects.create(
            user=self.user,
            message="Test SMS",
            channel="sms",
            sms_status="pending"
        )

        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "acknowledge": "success",
                "response": {"message_id": "msg_123"}
            }
            mock_get.return_value = mock_response

            status = NotificationService.send_sms(notif)

            self.assertEqual(status, "sent")
            notif.refresh_from_db()
            self.assertEqual(notif.sms_status, "sent")
            self.assertEqual(notif.sms_message_id, "msg_123")

    @override_settings(AFROAPI_KEY='test_key', AFROMESSAGE_SENDER='TEST')
    def test_send_sms_failure(self):
        """Test SMS sending failure"""
        notif = Notification.objects.create(
            user=self.user,
            message="Test SMS",
            channel="sms",
            sms_status="pending"
        )

        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 400
            mock_response.text = "Bad Request"
            mock_get.return_value = mock_response

            status = NotificationService.send_sms(notif)

            self.assertEqual(status, "failed")
            notif.refresh_from_db()
            self.assertEqual(notif.sms_status, "failed")

    def test_send_sms_no_phone(self):
        """Test SMS sending when user has no phone number"""
        user_no_phone = User.objects.create_user(
            email='nophone@example.com',
            full_name='No Phone User',
            password='testpass123'
        )

        notif = Notification.objects.create(
            user=user_no_phone,
            message="Test SMS",
            channel="sms",
            sms_status="pending"
        )

        status = NotificationService.send_sms(notif)

        self.assertEqual(status, "failed")
        notif.refresh_from_db()
        self.assertEqual(notif.sms_status, "failed")

    @override_settings(AFROAPI_KEY=None)
    def test_send_sms_no_config(self):
        """Test SMS sending when API config is missing"""
        notif = Notification.objects.create(
            user=self.user,
            message="Test SMS",
            channel="sms",
            sms_status="pending"
        )

        status = NotificationService.send_sms(notif)

        self.assertEqual(status, "failed")
        notif.refresh_from_db()
        self.assertEqual(notif.sms_status, "failed")


class NotificationTasksTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='test@example.com',
            full_name='Test User',
            password='testpass123',
            phone_number='+251911123456'
        )

        # Create equb and cycle for payment reminder tests
        self.equb = Equb.objects.create(
            name='Test Equb',
            contribution_amount=100.00,
            frequency='weekly',
            admin_user=self.user,
            start_date=timezone.now().date(),
            status='active',
            max_members=2,
            total_cycles=3
        )

        self.membership = Membership.objects.create(
            user=self.user,
            equb=self.equb,
            status='active'
        )

        self.cycle = Cycle.objects.create(
            equb=self.equb,
            cycle_number=1,
            start_date=timezone.now(),
            status='active'
        )

    @override_settings(AFROAPI_KEY='test_key', AFROMESSAGE_SENDER='TEST')
    def test_send_sms_notifications_task(self):
        """Test the send_sms_notifications Celery task"""
        # Create pending SMS notifications
        notif1 = Notification.objects.create(
            user=self.user,
            message="SMS 1",
            channel="sms",
            sms_status="pending"
        )

        notif2 = Notification.objects.create(
            user=self.user,
            message="SMS 2",
            channel="both",
            sms_status="pending"
        )

        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "acknowledge": "success",
                "response": {"message_id": "msg_123"}
            }
            mock_get.return_value = mock_response

            result = send_sms_notifications()

            self.assertIn("Processed 2 SMS notifications", result)
            self.assertIn("2 sent", result)

            notif1.refresh_from_db()
            notif2.refresh_from_db()
            self.assertEqual(notif1.sms_status, "sent")
            self.assertEqual(notif2.sms_status, "sent")

    def test_send_payment_reminders_task(self):
        """Test the send_payment_reminders Celery task"""
        # Create a payment due soon
        payment = Payment.objects.create(
            membership=self.membership,
            cycle=self.cycle,
            amount=100.00,
            due_date=timezone.now() + timedelta(hours=12),
            status='pending'
        )

        initial_count = Notification.objects.filter(type='reminder').count()

        result = send_payment_reminders()

        self.assertIn("Sent 1 payment reminders", result)

        final_count = Notification.objects.filter(type='reminder').count()
        self.assertEqual(final_count, initial_count + 1)

    def test_send_bulk_notifications_task(self):
        """Test the send_bulk_notifications Celery task"""
        user2 = User.objects.create_user(
            email='user2@example.com',
            full_name='User 2',
            password='testpass123'
        )

        user_ids = [str(self.user.id), str(user2.id)]

        initial_count = Notification.objects.count()

        result = send_bulk_notifications(
            user_ids=user_ids,
            message="Bulk test message",
            notif_type="info",
            channel="app"
        )

        self.assertIn("Sent notifications to 2 users", result)

        final_count = Notification.objects.count()
        self.assertEqual(final_count, initial_count + 2)

    def test_cleanup_old_notifications_task(self):
        """Test the cleanup_old_notifications Celery task"""
        # Create old notification
        old_date = timezone.now() - timedelta(days=100)
        old_notif = Notification.objects.create(
            user=self.user,
            message="Old notification"
        )
        # Force the created_at to be old
        Notification.objects.filter(id=old_notif.id).update(created_at=old_date)

        # Create recent notification
        Notification.objects.create(
            user=self.user,
            message="Recent notification"
        )

        initial_count = Notification.objects.count()

        result = cleanup_old_notifications()

        self.assertIn("Cleaned up 1 notifications", result)

        final_count = Notification.objects.count()
        self.assertEqual(final_count, initial_count - 1)

    @override_settings(AFROAPI_KEY='test_key', AFROMESSAGE_SENDER='TEST')
    def test_retry_failed_sms_task(self):
        """Test the retry_failed_sms Celery task"""
        # Create failed SMS notification
        failed_notif = Notification.objects.create(
            user=self.user,
            message="Failed SMS",
            channel="sms",
            sms_status="failed",
            sms_retry_count=1,
            created_at=timezone.now() - timedelta(hours=1)
        )

        with patch('equb_app.services.requests.get') as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "acknowledge": "success",
                "response": {"message_id": "retry_msg_123"}
            }
            mock_get.return_value = mock_response

            result = retry_failed_sms()

            self.assertIn("Retried 1 SMS notifications", result)
            self.assertIn("1 succeeded", result)

            failed_notif.refresh_from_db()
            self.assertEqual(failed_notif.sms_status, "sent")
            self.assertEqual(failed_notif.sms_retry_count, 2)

    def test_retry_failed_sms_max_attempts(self):
        """Test retry_failed_sms when max attempts reached"""
        # Create failed SMS notification at max retries
        failed_notif = Notification.objects.create(
            user=self.user,
            message="Failed SMS",
            channel="sms",
            sms_status="failed",
            sms_retry_count=3,
            created_at=timezone.now() - timedelta(hours=1)
        )

        result = retry_failed_sms()

        self.assertIn("permanently failed", result)

        failed_notif.refresh_from_db()
        self.assertEqual(failed_notif.sms_status, "failed")
        self.assertEqual(failed_notif.sms_retry_count, 3)  # Should not increment beyond 3

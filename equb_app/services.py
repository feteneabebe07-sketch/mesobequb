import re
import requests
import logging
from django.conf import settings
from django.utils import timezone
from equb_app.models import Notification, User
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

class NotificationService:

    # =========================================================================
    # 🟢 Helper: Get final message in user's language
    # =========================================================================
    @staticmethod
    def get_final_message(notif: Notification) -> str:
        """
        Returns the message in the user's preferred language.
        """
        lang = notif.user.language_pref or 'am'

        message_map = {
            'en': notif.message_en,
            'am': notif.message_am or notif.message_en,
            'or': notif.message_or or notif.message_en,
            'ti': notif.message_ti or notif.message_en,
        }

        return message_map.get(lang, notif.message_en)

    # =========================================================================
    # 🟢 Create notification with multi-language support
    # =========================================================================
    @staticmethod
    def create_multi_language_notification(
        user: User,
        message_en: str,
        message_am: str = "",
        message_or: str = "",
        message_ti: str = "",
        notif_type: str = "info",
        channel: str = "app",
        
        **kwargs
    ) -> Optional[Notification]:

        try:
            user_lang = user.language_pref or 'am'

            # Template maps
            message_map = {
                'en': message_en,
                'am': message_am or message_en,
                'or': message_or or message_en,
                'ti': message_ti or message_en,
            }

            final_message = message_map.get(user_lang, message_en)

           
            # Create notification WITHOUT 'message' field
            notif = Notification.objects.create(
                user=user,
                message_en=message_en,
                message_am=message_am,
                message_or=message_or,
                message_ti=message_ti,
                type=notif_type,
                channel=channel,
                
                sms_status="pending" if channel in ["sms", "both"] else None,
                **kwargs
            )

            # Send SMS if required
            if channel in ["sms", "both"] and user.phone_number:
                NotificationService.send_sms(notif)

            logger.info(f"Multi-language notification created for user {user.id} in {user_lang}")
            return notif

        except Exception as e:
            logger.error(f"Error creating multi-language notification for user {user.id}: {str(e)}")
            return None

    # =========================================================================
    # 🟢 Legacy single-language method (converted to EN)
    # =========================================================================
    @staticmethod
    def create(
        user: User,
        message: str,
        notif_type: str = "info",
        channel: str = "app",
        **kwargs
    ) -> Notification:

        notif = Notification.objects.create(
            user=user,
            message_en=message,
            type=notif_type,
            channel=channel,
            sms_status="pending" if channel in ["sms", "both"] else None,
            **kwargs
        )

        if channel in ["sms", "both"] and user.phone_number:
            NotificationService.send_sms(notif)

        return notif

    # =========================================================================
    # 🟢 Bulk notifications
    # =========================================================================
    @staticmethod
    def send_bulk_notifications(
        users: List[User],
        message_en: str,
        message_am: str = "",
        message_or: str = "",
        message_ti: str = "",
        **kwargs
    ) -> Dict:

        results = {
            'success': 0,
            'failed': 0,
            'language_breakdown': {'en': 0, 'am': 0, 'or': 0, 'ti': 0},
            'details': []
        }

        for user in users:
            try:
                notif = NotificationService.create_multi_language_notification(
                    user=user,
                    message_en=message_en,
                    message_am=message_am,
                    message_or=message_or,
                    message_ti=message_ti,
                    **kwargs
                )

                if notif:
                    results['success'] += 1
                    lang = user.language_pref or 'am'
                    results['language_breakdown'][lang] += 1
                    results['details'].append({
                        'user_id': user.id,
                        'language': lang,
                        'status': 'success',
                        'notification_id': notif.id
                    })
                else:
                    results['failed'] += 1

            except Exception as e:
                results['failed'] += 1
                results['details'].append({
                    'user_id': user.id,
                    'status': 'error',
                    'error': str(e)
                })

        logger.info(f"Bulk notification completed: {results['success']} success, {results['failed']} failed")
        return results

    # =========================================================================
    # 🟢 Template Management
    # =========================================================================
    @staticmethod
    def get_predefined_templates() -> Dict:
        return {
            'payment_reminder': {
                'en': 'Your payment of [amount] for [equb_name] is due on [date].',
                'am': 'የ[amount] ክፍያዎ ለ[equb_name] በ[date] ይጠናቀቃል።',
                'or': '[amount] kaffalti [equb_name] f [date] xumura.',
                'ti': '[amount] ክፍሊትካ ን[equb_name] ኣብ [date] ይውድእ።',
            },
            # Add more templates...
        }

    # =========================================================================
    # 🟢 Phone number cleanup
    # =========================================================================
    @staticmethod
    def clean_phone_number(phone: str) -> Optional[str]:
        if not phone:
            return None

        phone = re.sub(r"[\s\-\(\)]", "", phone)

        if phone.startswith("+2519") and len(phone) == 13:
            return phone
        elif phone.startswith("2519") and len(phone) == 12:
            return f"+{phone}"
        elif phone.startswith("09") and len(phone) == 10:
            return f"+251{phone[1:]}"
        elif phone.startswith("9") and len(phone) == 9:
            return f"+251{phone}"
        return None

    # =========================================================================
    # 🟢 SMS Sender
    # =========================================================================
    @staticmethod
    def send_sms(notif: Notification) -> str:
        try:
            token = getattr(settings, 'AFROAPI_KEY', '')
            sender = getattr(settings, 'AFROMESSAGE_SENDER', '')

            if not token or not sender:
                logger.error(f"SMS config missing for notification {notif.id}")
                notif.sms_status = 'failed'
                notif.save(update_fields=["sms_status"])
                return 'failed'

            raw_phone = notif.user.phone_number
            to = NotificationService.clean_phone_number(raw_phone)

            if not to:
                logger.error(f"Invalid phone for user {notif.user.id}: {raw_phone}")
                notif.sms_status = 'failed'
                notif.save(update_fields=["sms_status"])
                return 'failed'

            # 🟢 Get message in user's language
            message = NotificationService.get_final_message(notif)

            url = "https://api.afromessage.com/api/send"
            params = {
                "from": "",
                "sender": sender,
                "to": to,
                "message": message,
                "callback": "",
            }
            headers = {"Authorization": f"Bearer {token}"}

            logger.info(f"Sending SMS to {to} for notif {notif.id}")
            response = requests.get(url, headers=headers, params=params, timeout=30)

            if response.status_code == 200:
                data = response.json()
                if data.get("acknowledge") == "success":
                    notif.sms_status = "sent"
                    notif.sms_message_id = data["response"].get("message_id")
                else:
                    notif.sms_status = "failed"
            else:
                notif.sms_status = "failed"

        except Exception as e:
            logger.error(f"Unexpected SMS error: {str(e)}")
            notif.sms_status = "failed"

        notif.save(update_fields=["sms_status", "sms_message_id"])
        return notif.sms_status

    # =========================================================================
    # 🟢 Retry Failed SMS
    # =========================================================================
    @staticmethod
    def retry_failed_sms(notification_id: int) -> bool:
        try:
            notif = Notification.objects.get(id=notification_id)
            if notif.sms_status == 'failed':
                return NotificationService.send_sms(notif) == 'sent'
            return False
        except Notification.DoesNotExist:
            logger.error(f"Notification {notification_id} not found")
            return False

    # =========================================================================
    # 🟢 User Language Distribution
    # =========================================================================
    @staticmethod
    def get_user_language_distribution(users: List[User]) -> Dict[str, int]:
        dist = {'en': 0, 'am': 0, 'or': 0, 'ti': 0}
        for user in users:
            lang = user.language_pref or 'am'
            dist[lang] += 1
        return dist

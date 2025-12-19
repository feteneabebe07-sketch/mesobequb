import requests
from django.conf import settings

def send_sms(to, message, sender=None, from_number="", callback=""):
    """
    Send SMS via Afromessage API.
    """

    url = settings.AFROMESSAGE_API_URL
    token = settings.AFROMESSAGE_TOKEN
    sender_name = sender or settings.AFROMESSAGE_SENDER

    # Build query params (like http_build_query in PHP)
    params = {
        "from": from_number,
        "sender": sender_name,
        "to": to,
        "message": message,
        "callback": callback,
    }

    headers = {
        "Authorization": f"Bearer {token}"
    }

    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("acknowledge") == "success":
                return {"status": "success", "response": data}
            return {"status": "failed", "response": data}
        else:
            return {"status": "http_error", "code": response.status_code, "response": response.text}
    except requests.exceptions.RequestException as e:
        return {"status": "error", "message": str(e)}

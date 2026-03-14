import requests
import base64
from datetime import datetime
from django.conf import settings
import logging
import threading
import time
import uuid

logger = logging.getLogger(__name__)

class MpesaService:
    def __init__(self):
        self.consumer_key = getattr(settings, 'MPESA_CONSUMER_KEY', '')
        self.consumer_secret = getattr(settings, 'MPESA_CONSUMER_SECRET', '')
        self.passkey = getattr(settings, 'MPESA_PASSKEY', '')
        self.shortcode = getattr(settings, 'MPESA_BUSINESS_SHORTCODE', '174379')
        self.is_mock = getattr(settings, 'MPESA_USE_MOCK', True)
        # Use only the domain as base_url
        self.base_url = "https://sandbox.safaricom.co.ke" 

    def get_access_token(self):
        """Generates Daraja API access token or returns mock token."""
        if self.is_mock:
            logger.info("M-Pesa Mock Mode: Returning fake access token.")
            return "mock_access_token_123456789"

        api_url = f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials"
        credentials = f"{self.consumer_key}:{self.consumer_secret}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        headers = {"Authorization": f"Basic {encoded_credentials}"}
        
        try:
            response = requests.get(api_url, headers=headers)
            response.raise_for_status()
            return response.json()['access_token']
        except Exception as e:
            logger.error(f"Error generating M-Pesa access token: {e}")
            return None

    def _trigger_mock_callback(self, checkout_id, amount, phone):
        """Simulates a callback from Safaricom after a delay."""
        time.sleep(3) # Wait for 3 seconds as requested
        
        callback_url = getattr(settings, 'MPESA_CALLBACK_URL', '')
        if not callback_url:
            # Fallback for local development if not set in .env
            callback_url = "http://127.0.0.1:8000/payments/mpesa-callback/"
            
        logger.info(f"M-Pesa Mock: Triggering auto-callback to {callback_url}")
        
        payload = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": "MOCK-MERCHANT-ID",
                    "CheckoutRequestID": checkout_id,
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": float(amount)},
                            {"Name": "MpesaReceiptNumber", "Value": f"MOCK{uuid.uuid4().hex[:6].upper()}"},
                            {"Name": "TransactionDate", "Value": datetime.now().strftime('%Y%m%d%H%M%S')},
                            {"Name": "PhoneNumber", "Value": phone}
                        ]
                    }
                }
            }
        }
        
        try:
            requests.post(callback_url, json=payload, timeout=5)
        except Exception as e:
            logger.error(f"Error triggering mock callback: {e}")

    def initiate_stk_push(self, phone, amount, reference, description="Rent Payment"):
        """Initiates an STK Push (Lipa Na M-Pesa Online) or simulates it in mock mode."""
        access_token = self.get_access_token()
        if not access_token:
            return {"error": "Failed to get access token"}

        if self.is_mock:
            checkout_id = f"ws_CO_{uuid.uuid4().hex[:12]}"
            logger.info(f"M-Pesa Mock Mode: Simulating successful STK Push for {phone}. CheckoutRequestID: {checkout_id}")
            
            # Start background thread for auto-acceptance
            threading.Thread(
                target=self._trigger_mock_callback,
                args=(checkout_id, amount, phone),
                daemon=True
            ).start()
            
            return {
                "CheckoutRequestID": checkout_id,
                "ResponseCode": "0",
                "ResponseDescription": "Success. Request accepted for processing",
                "CustomerMessage": "Success. Request accepted for processing"
            }

        api_url = f"{self.base_url}/mpesa/stkpush/v1/processrequest"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
        
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password_str = f"{self.shortcode}{self.passkey}{timestamp}"
        password = base64.b64encode(password_str.encode()).decode()
        
        # Ensure phone is in format 2547XXXXXXXX
        if phone.startswith('0'):
            phone = '254' + phone[1:]
        elif phone.startswith('+'):
            phone = phone[1:]
        
        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(amount),
            "PartyA": phone,
            "PartyB": self.shortcode,
            "PhoneNumber": phone,
            "CallBackURL": getattr(settings, 'MPESA_CALLBACK_URL', ''),
            "AccountReference": reference,
            "TransactionDesc": description
        }
        
        try:
            response = requests.post(api_url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error initiating STK Push: {e}")
            return {"error": str(e)}

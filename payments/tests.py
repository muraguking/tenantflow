from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from .models import Payment
from .mpesa_service import MpesaService
from unittest.mock import patch, MagicMock
from properties.models import TenantProfile
import json

User = get_user_model()

@override_settings(MPESA_USE_MOCK=False)
class MpesaIntegrationTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testtenant', password='password', role=User.Role.TENANT)
        # Create property and unit
        from properties.models import Property, Unit
        self.landlord = User.objects.create_user(username='landlord', password='password', role=User.Role.LANDLORD)
        self.property = Property.objects.create(landlord=self.landlord, property_name="Test Property")
        self.unit = Unit.objects.create(property=self.property, unit_number="A1", rent_amount=1000)
        
        # Create profile which is required by the callback view
        self.profile = TenantProfile.objects.create(user=self.user, assigned_unit=self.unit)
        self.payment = Payment.objects.create(
            tenant=self.user,
            unit=self.unit,
            amount=1000,
            phone_number='254712345678',
            status=Payment.Status.PENDING,
            checkout_request_id='ws_CO_123456789'
        )

    @patch('requests.post')
    @patch('requests.get')
    def test_get_access_token(self, mock_get, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'access_token': 'fake_token'}
        mock_get.return_value = mock_response
        
        service = MpesaService()
        token = service.get_access_token()
        self.assertEqual(token, 'fake_token')

    @patch('requests.post')
    @patch.object(MpesaService, 'get_access_token')
    def test_initiate_stk_push(self, mock_get_token, mock_post):
        mock_get_token.return_value = 'fake_token'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'CheckoutRequestID': 'ws_CO_123456789', 'ResponseCode': '0'}
        mock_post.return_value = mock_response
        
        service = MpesaService()
        response = service.initiate_stk_push('254712345678', 1000, 'PAY-1')
        self.assertEqual(response.get('CheckoutRequestID'), 'ws_CO_123456789')

    def test_callback_view_success(self):
        callback_data = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": "29115-34620-1",
                    "CheckoutRequestID": "ws_CO_123456789",
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": 1.00},
                            {"Name": "MpesaReceiptNumber", "Value": "NLJ7RT6P2P"},
                            {"Name": "TransactionDate", "Value": 20170727154800},
                            {"Name": "PhoneNumber", "Value": 254712345678}
                        ]
                    }
                }
            }
        }
        with patch('properties.models.TenantProfile.advance_rent_date', return_value=None):
            response = self.client.post('/payments/mpesa-callback/', data=json.dumps(callback_data), content_type='application/json')
            self.assertEqual(response.status_code, 200)
            self.payment.refresh_from_db()
            self.assertEqual(self.payment.status, Payment.Status.SUCCESS)
            self.assertEqual(self.payment.transaction_id, "NLJ7RT6P2P")

    def test_advance_rent_date_multi_month(self):
        from datetime import date
        self.profile.move_in_date = date(2026, 1, 1)
        self.profile.manual_rent_due_date = date(2026, 2, 1)
        self.profile.save()
        
        # Advance by 2 months
        self.profile.advance_rent_date(months=2)
        self.assertEqual(self.profile.manual_rent_due_date, date(2026, 4, 1))
        
        # Advance by another 3 months
        self.profile.advance_rent_date(months=3)
        self.assertEqual(self.profile.manual_rent_due_date, date(2026, 7, 1))

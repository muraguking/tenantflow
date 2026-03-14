from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Payment
from .forms import PaymentForm
from properties.models import TenantProfile
from .mpesa_service import MpesaService
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
import json
import uuid
import logging

logger = logging.getLogger(__name__)

@login_required
def checkout(request):
    try:
        profile = request.user.tenant_profile
        if not profile.assigned_unit:
            messages.error(request, "You are not assigned to any unit.")
            return redirect('dashboard')
    except TenantProfile.DoesNotExist:
        messages.error(request, "Tenant profile not found.")
        return redirect('dashboard')

    initial_data = {
        'amount': profile.assigned_unit.rent_amount,
    }

    if request.method == 'POST':
        form = PaymentForm(request.POST)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.tenant = request.user
            payment.unit = profile.assigned_unit
            payment.status = Payment.Status.PENDING
            payment.save()

            # Trigger real M-Pesa STK Push
            mpesa_service = MpesaService()
            
            # Recalculate amount based on months if provided
            months_paid = int(form.cleaned_data.get('months', 1))
            payment.amount = payment.unit.rent_amount * months_paid
            payment.save()

            response = mpesa_service.initiate_stk_push(
                payment.phone_number, 
                payment.amount, 
                f"PAY-{payment.id}",
                description=f"Rent for {payment.unit.unit_number} ({months_paid} months)"
            )

            if "CheckoutRequestID" in response:
                payment.checkout_request_id = response["CheckoutRequestID"]
                payment.save()
                messages.success(request, "Processing your payment. Please wait...")
            else:
                error_msg = response.get("error", "Failed to initiate M-Pesa payment.")
                messages.error(request, error_msg)
                payment.status = Payment.Status.FAILED
                payment.save()
            
            return redirect('dashboard')
    else:
        form = PaymentForm(initial=initial_data)

    return render(request, 'payments/checkout.html', {'form': form, 'profile': profile})

@login_required
def payment_history(request):
    payments = Payment.objects.filter(tenant=request.user).order_by('-created_at')
    return render(request, 'payments/history.html', {'payments': payments})

@csrf_exempt
def mpesa_callback(request):
    """Handles M-Pesa STK Push callback from Safaricom."""
    if request.method != 'POST':
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid request method"}, status=405)

    try:
        data = json.loads(request.body)
        stk_callback = data['Body']['stkCallback']
        checkout_request_id = stk_callback['CheckoutRequestID']
        result_code = stk_callback['ResultCode']
        result_desc = stk_callback['ResultDesc']

        payment = Payment.objects.filter(checkout_request_id=checkout_request_id).first()
        if not payment:
            return JsonResponse({"ResultCode": 1, "ResultDesc": "Payment not found"}, status=404)

        if result_code == 0:
            # Success
            payment.status = Payment.Status.SUCCESS
            # Extract MpesaReceiptNumber
            callback_metadata = stk_callback.get('CallbackMetadata', {}).get('Item', [])
            for item in callback_metadata:
                if item['Name'] == 'MpesaReceiptNumber':
                    payment.transaction_id = item['Value']
                    break
            payment.save()
            
            # Calculate months paid
            if payment.unit and payment.unit.rent_amount > 0:
                months_paid = int(payment.amount // payment.unit.rent_amount)
                
                # Advance rent due date for the tenant
                profile = payment.tenant.tenant_profile
                profile.advance_rent_date(months=months_paid)
                logger.info(f"Payment {payment.id} successful. Rent advanced by {months_paid} months.")
            else:
                logger.warning(f"Payment {payment.id} successful but unit or rent_amount missing. Date not advanced.")
        else:
            # Failed
            payment.status = Payment.Status.FAILED
            payment.save()
            logger.warning(f"Payment {payment.id} failed: {result_desc}")

        return JsonResponse({"ResultCode": 0, "ResultDesc": "Success"})

    except Exception as e:
        logger.error(f"Error processing M-Pesa callback: {e}")
        return JsonResponse({"ResultCode": 1, "ResultDesc": str(e)}, status=500)

from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import LandlordRegistrationForm, TenantRegistrationForm
from properties.models import Property, Unit, TenantProfile
from payments.models import Payment

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    return render(request, 'users/login.html', {'form': form})

def logout_view(request):
    logout(request)
    messages.info(request, "You have successfully logged out.")
    return redirect('home')

def register_choice(request):
    return render(request, 'users/register.html')

def register_landlord(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = LandlordRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Landlord account created successfully! Please add your properties.")
            return redirect('dashboard')
        else:
            for error in form.errors.values():
                messages.error(request, error)
    else:
        form = LandlordRegistrationForm()
    return render(request, 'users/register_landlord.html', {'form': form})

def register_tenant(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = TenantRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            TenantProfile.objects.create(user=user)
            login(request, user)
            messages.success(request, "Tenant account created successfully!")
            return redirect('dashboard')
        else:
            for error in form.errors.values():
                messages.error(request, error)
    else:
        form = TenantRegistrationForm()
    return render(request, 'users/register_tenant.html', {'form': form})

@login_required
def dashboard(request):
    if request.user.is_landlord:
        properties = request.user.properties.all()
        total_properties = properties.count()
        total_units = Unit.objects.filter(property__in=properties).count()
        occupied_units = Unit.objects.filter(property__in=properties, is_occupied=True).count()
        total_tenants = TenantProfile.objects.filter(assigned_unit__property__in=properties).count()
        upcoming_dues = TenantProfile.objects.filter(assigned_unit__property__landlord=request.user).exclude(move_in_date__isnull=True).order_by('move_in_date')[:5]
        # The original sorting by days_until_rent_due is removed as the query now orders by move_in_date
        
        recent_payments = Payment.objects.filter(unit__property__landlord=request.user).order_by('-created_at')[:10]
        
        context = {
            'total_properties': total_properties,
            'total_units': total_units,
            'occupied_units': occupied_units,
            'total_tenants': total_tenants,
            'upcoming_dues': upcoming_dues,
            'recent_payments': recent_payments,
        }
        return render(request, 'dashboard/landlord.html', context)
        
    elif request.user.is_tenant:
        try:
            profile = request.user.tenant_profile
        except TenantProfile.DoesNotExist:
            profile = TenantProfile.objects.create(user=request.user)
            
        unit = profile.assigned_unit
        
        context = {
            'unit': unit,
            'property': unit.property if unit else None,
            'profile': profile,
        }
        return render(request, 'dashboard/tenant.html', context)
        
    elif request.user.is_admin:
        from users.models import User
        context = {
            'total_landlords': User.objects.filter(role=User.Role.LANDLORD).count(),
            'total_tenants': User.objects.filter(role=User.Role.TENANT).count(),
            'total_properties': Property.objects.count(),
        }
        return render(request, 'dashboard/admin.html', context)
    
    return redirect('home')

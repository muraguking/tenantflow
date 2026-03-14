from django.db import models
from django.conf import settings

class Property(models.Model):
    landlord = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='properties')
    property_name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    number_of_units = models.IntegerField(default=0)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.property_name

class Unit(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='units')
    unit_number = models.CharField(max_length=50)
    rent_amount = models.DecimalField(max_digits=10, decimal_places=2)
    is_occupied = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.property.property_name} - {self.unit_number}"

class TenantProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tenant_profile')
    assigned_unit = models.ForeignKey(Unit, on_delete=models.SET_NULL, null=True, blank=True, related_name='tenants')
    move_in_date = models.DateField(null=True, blank=True)
    manual_rent_due_date = models.DateField(null=True, blank=True, help_text="Manually override the next rent due date")

    def __str__(self):
        return f"Tenant Profile: {self.user.username}"

    @property
    def next_rent_due_date(self):
        if self.manual_rent_due_date:
            return self.manual_rent_due_date
            
        if not self.move_in_date:
            return None
        from datetime import date
        today = date.today()
        year, month = today.year, today.month
        try:
            due_this_month = date(year, month, self.move_in_date.day)
        except ValueError:
            import calendar
            last_day = calendar.monthrange(year, month)[1]
            due_this_month = date(year, month, last_day)
            
        if today > due_this_month:
            month += 1
            if month > 12:
                month = 1
                year += 1
            try:
                due = date(year, month, self.move_in_date.day)
            except ValueError:
                import calendar
                last_day = calendar.monthrange(year, month)[1]
                due = date(year, month, last_day)
            return due
        return due_this_month

    def advance_rent_date(self, months=1):
        """Advances the next rent due date by the specified number of months."""
        if months < 1:
            return

        current_due = self.next_rent_due_date
        if not current_due:
            return
            
        import calendar
        from datetime import date
        
        target_year = current_due.year
        target_month = current_due.month
        
        for _ in range(months):
            target_month += 1
            if target_month > 12:
                target_month = 1
                target_year += 1
        
        # Try to keep the same day of the month as move_in_date if available
        target_day = self.move_in_date.day if self.move_in_date else current_due.day
        
        # Handle different month lengths (e.g., Jan 31st -> Feb 28/29th)
        last_day_of_target_month = calendar.monthrange(target_year, target_month)[1]
        final_day = min(target_day, last_day_of_target_month)
        
        self.manual_rent_due_date = date(target_year, target_month, final_day)
        self.save()

    @property
    def days_until_rent_due(self):
        due = self.next_rent_due_date
        if not due:
            return None
        from datetime import date
        return (due - date.today()).days

    @property
    def overdue_days(self):
        days = self.days_until_rent_due
        if days is not None and days < 0:
            return abs(days)
        return 0

    @property
    def rent_due_color(self):
        days = self.days_until_rent_due
        if days is None:
            return "transparent"
        if days < 0:
            return "#f44336"
        elif days <= 3:
            return "#ff9800"
        return "#4caf50"
        
    @property
    def rent_due_text_color(self):
        days = self.days_until_rent_due
        if days is None:
            return "inherit"
        if days < 0:
            return "#ffb4ab"
        elif days <= 3:
            return "#ff9800"
        return "#b3c5ff"

from equb_app.models import Equb, User, Notification

def admin_sidebar_stats(request):
    return {
        "total_users": User.objects.count(),
        "total_equbs": Equb.objects.count(),
        "unread_notifications": Notification.objects.filter( is_read=False).count(),
        'pending_payouts_count': Payout.objects.filter(status='pending').count()
        
        
    }

from django.db.models import Sum
from decimal import Decimal
from .models import Payout
from datetime import timezone,timedelta
def revenue_context(request):
    """Add revenue data to all templates"""
    if request.user.is_authenticated:
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        revenue_total = Payout.objects.aggregate(
            total=Sum('fee_amount')
        )['total'] or Decimal('0')
        
        revenue_today = Payout.objects.filter(
            processed_date__date=today
        ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
        
        revenue_week = Payout.objects.filter(
            processed_date__date__gte=week_ago
        ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
        
        return {
            'revenue_total': revenue_total,
            'revenue_today': revenue_today,
            'revenue_week': revenue_week,
        }
    
    return {}
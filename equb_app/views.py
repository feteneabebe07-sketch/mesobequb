from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponse
from decimal import Decimal
from .models import *
from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from .forms import AdminUserCreationForm
from .models import AdminUser
import logging


logger = logging.getLogger(__name__)
def admin_login(request):
    """
    Admin login view - standalone admin page (no sidebar)
    """

    # If already authenticated → redirect by role
    if request.user.is_authenticated:
        if hasattr(request.user, 'role') and request.user.role == 'cashier':
            return redirect('cashier_app:cashier_dashboard')
        return redirect('equb_app:admin_dashboard')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)

        if form.is_valid():
            # AuthenticationForm uses username field → mapped to email
            email = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')

            # Authenticate using email
            user = authenticate(request, email=email, password=password)

            if user:
                # Ensure only admin-like users can log in here
                if isinstance(user, AdminUser):
                    login(request, user)
                    messages.success(request, f"Welcome back, {user.full_name}!")

                    next_url = request.GET.get('next')
                    return redirect(next_url) if next_url else redirect('equb_app:admin_dashboard')
                else:
                    messages.error(request, "Access denied — admin privileges required.")
            else:
                messages.error(request, "Invalid email or password.")
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = AuthenticationForm()

    return render(request, 'registration/login.html', {
        'form': form,
        'title': 'Admin Login'
    })


def admin_signup(request):
    """
    Admin signup view - standalone page for creating new admin accounts
    """
    # Redirect if already authenticated
    if request.user.is_authenticated:
        return redirect('equb_app:admin_dashboard')
    
    if request.method == 'POST':
        form = AdminUserCreationForm(request.POST)
        
        if form.is_valid():
            try:
                user = form.save(commit=False)
                
                # Set additional fields if needed
                user.is_active = True
                user.email_verified = True  # Auto-verify for admin users
                
                user.save()
                
                # Log the user in after successful registration
                login(request, user)
                
                messages.success(request, f'Account created successfully! Welcome, {user.full_name}!')
                return redirect('equb_app:admin_dashboard')
                
            except Exception as e:
                messages.error(request, f'Error creating account: {str(e)}')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminUserCreationForm()
    
    return render(request, 'registration/signup.html', {
        'form': form,
        'title': 'Admin Signup'
    })

@login_required
def admin_logout(request):
    """
    Admin logout view
    """
    if request.method == 'POST':
        logout(request)
        messages.info(request, 'You have been successfully logged out.')
        return redirect('equb_app:admin_login')
    
    # If GET request, show confirmation page
    return render(request, 'registration/logout_confirmation.html')

def logout_confirmation(request):
    """
    Simple logout confirmation page
    """
    return render(request, 'registration/logout_confirmation.html')

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.db.models import Sum, Count, Q
from django.utils import timezone
from datetime import timedelta
from .models import User, Equb, Payment, Notification, Transaction, Draw, Cycle, Membership, AdminUser
from django.utils.dateparse import parse_datetime
# In your views.py
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
import json

@csrf_exempt
@require_http_methods(["GET"])
def equb_members(request, equb_id):
    try:
        equb = Equb.objects.get(id=equb_id)
        members = equb.memberships.select_related('user').all()
        
        members_data = []
        for membership in members:
            members_data.append({
                'id': membership.id,
                'user_id': membership.user.id,
                'user_name': membership.user.full_name,
                'user_email': membership.user.email,
                'status': membership.status,
                'join_date': membership.join_date.isoformat(),
                'has_won': membership.has_won,
                'win_round': membership.win_round
            })
        
        return JsonResponse({
            'success': True,
            'members': members_data
        })
    except Equb.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Equb not found'
        }, status=404)

@csrf_exempt
@require_http_methods(["POST"])
def add_member_to_equb(request, equb_id):
    """Add multiple users to equb by user IDs"""
    try:
        data = json.loads(request.body)
        user_ids = data.get('user_ids', [])
        
        # Support both single email and multiple user_ids for backward compatibility
        user_email = data.get('user_email')
        
        if not user_ids and not user_email:
            return JsonResponse({
                'success': False,
                'message': 'No user IDs or email provided'
            }, status=400)
        
        from django.db import transaction

        added_count = 0
        errors = []
        
        # Handle single email (legacy support)
        if user_email and not user_ids:
            try:
                
                user = User.objects.get(email=user_email)
                user_ids = [user.id]
            except User.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'message': f'User with email {user_email} not found'
                }, status=404)
        
        # Process multiple user IDs within a DB transaction to avoid race conditions
        with transaction.atomic():
            try:
                equb = Equb.objects.select_for_update().get(id=equb_id)
            except Equb.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'message': 'Equb not found'
                }, status=404)

            active_members_count = equb.memberships.filter(status='active').count()
            remaining_slots = max(0, equb.max_participants - active_members_count)

            if remaining_slots <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Equb is full. No more members can be added.'
                }, status=400)

            # Process multiple user IDs
            for user_id in user_ids:
                try:
                    user = User.objects.get(id=user_id)
                    
                    # Check if user is already a member
                    existing_membership = Membership.objects.filter(
                        equb=equb, 
                        user=user
                    ).first()
                    
                    if existing_membership:
                        errors.append(f"User {user.full_name or user.email} is already a member")
                        continue
                
                
                    # Create new membership
                    if remaining_slots <= 0:
                        errors.append(f"Equb has reached max participants; user {user.full_name or user.email} not added")
                        continue

                    Membership.objects.create(
                        user=user,
                        equb=equb,
                        status='active',
                        is_robot=True,
                    )
                    added_count += 1
                    remaining_slots -= 1
                
                except User.DoesNotExist:
                    errors.append(f"User with ID {user_id} not found")
                except Exception as e:
                    errors.append(f"Error adding user {user_id}: {str(e)}")
        
        message = f"Added {added_count} user{'s' if added_count != 1 else ''}"
        if errors:
            message += f". {len(errors)} error{'s' if len(errors) != 1 else ''} occurred"
        
        return JsonResponse({
            'success': True,
            'message': message,
            'added_count': added_count,
            'errors': errors
        })
        
    except Equb.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Equb not found'
        }, status=404)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)

@csrf_exempt
@require_http_methods(["DELETE"])
def remove_member_from_equb(request, equb_id, membership_id):
    try:
        membership = Membership.objects.get(id=membership_id, equb_id=equb_id)
        membership.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Member removed successfully'
        })
        
    except Membership.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Membership not found'
        }, status=404)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)
    


@csrf_exempt
@require_http_methods(["GET"])
def search_users(request):
    """Search users by detecting available fields in custom User model"""
    query = request.GET.get('q', '').strip()
    
    if len(query) < 2:
        return JsonResponse({
            'success': True,
            'users': []
        })
    
    try:
        # Import your custom User model - UPDATE THIS IMPORT
        from .models import User  # CHANGE THIS TO YOUR ACTUAL IMPORT
        
        # Build query based on available fields
        search_filters = Q()
        
        # Check which fields exist and add them to search
        if hasattr(User, 'full_name'):
            search_filters |= Q(full_name__icontains=query)
        if hasattr(User, 'first_name'):
            search_filters |= Q(first_name__icontains=query)
        if hasattr(User, 'last_name'):
            search_filters |= Q(last_name__icontains=query)
        if hasattr(User, 'phone'):
            search_filters |= Q(phone__icontains=query)
        if hasattr(User, 'email'):
            search_filters |= Q(email__icontains=query)
        if hasattr(User, 'username'):
            search_filters |= Q(username__icontains=query)
        
        # Apply filters and get results
        users = User.objects.filter(search_filters)
        
        # Filter by is_active if the field exists
        if hasattr(User, 'is_active'):
            users = users.filter(is_active=True)
        
        users = users[:10]  # Limit results
        
        users_data = []
        for user in users:
            user_data = {
                'id': user.id,
            }
            
            # Try to get full name in priority order
            full_name = ''
            if hasattr(user, 'full_name') and user.full_name:
                full_name = user.full_name
            elif hasattr(user, 'first_name') and hasattr(user, 'last_name'):
                full_name = f"{user.first_name} {user.last_name}".strip()
            
            # Fallback to email username or empty
            if not full_name and hasattr(user, 'email'):
                full_name = user.email.split('@')[0]
            elif not full_name and hasattr(user, 'username'):
                full_name = user.username
            
            user_data['full_name'] = full_name
            
            # Add other available fields
            if hasattr(user, 'email'):
                user_data['email'] = user.email
            if hasattr(user, 'phone'):
                user_data['phone'] = user.phone
            if hasattr(user, 'username'):
                user_data['username'] = user.username
            
            users_data.append(user_data)
        
        return JsonResponse({
            'success': True,
            'users': users_data
        })
        
    except ImportError as e:
        return JsonResponse({
            'success': False,
            'message': f"User model import error: {str(e)}"
        }, status=500)
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error in user search: {str(e)}")
        
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)
@login_required
def admin_dashboard(request):
    """Render the admin dashboard with real data."""
    
    today = timezone.now().date()
    week_ago = today - timedelta(days=7)
    month_ago = today - timedelta(days=30)
    year_ago = today - timedelta(days=365)

    # Basic stats
    total_users = User.objects.count()
    active_equbs = Equb.objects.filter(status='active').count()
    total_equbs = Equb.objects.count()
    forming_equbs = Equb.objects.filter(status='forming').count()
    completed_equbs = Equb.objects.filter(status='completed').count()
    
    if total_equbs > 0:
        progress_percent = (active_equbs / total_equbs) * 100
    else:
        progress_percent = 0

    # User growth stats
    new_users_today = User.objects.filter(created_at__date=today).count()
    new_users_week = User.objects.filter(created_at__date__gte=week_ago).count()
    new_users_month = User.objects.filter(created_at__date__gte=month_ago).count()

    # REVENUE CALCULATIONS BASED ON PLATFORM FEES (COMMISSIONS)
    # Calculate total platform fees from payouts
    revenue_total = Payout.objects.aggregate(
        total=Sum('fee_amount')
    )['total'] or Decimal('0')
    
    # Today's platform fees
    revenue_today = Payout.objects.filter(
        processed_date__date=today
    ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
    
    # Weekly platform fees
    revenue_week = Payout.objects.filter(
        processed_date__date__gte=week_ago
    ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
    
    # Monthly platform fees
    revenue_month = Payout.objects.filter(
        processed_date__date__gte=month_ago
    ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')

    # Pending payouts
    pending_payouts_count = Payout.objects.filter(status='pending').count()
    
    # Unread notifications
    notifications_unread = Notification.objects.count()

    # Recent equbs with more details
    recent_equbs = Equb.objects.select_related('admin_user', 'equb_type').order_by('-created_at')[:6]

    # Upcoming draws (next 7 days)
    upcoming_draws = Equb.objects.filter(
        status='active',
        next_draw_date__gte=timezone.now(),
        next_draw_date__lte=timezone.now() + timedelta(days=7)
    ).order_by('next_draw_date')[:5]

    # System health metrics
    active_memberships = Membership.objects.filter(status='active').count()
    completed_draws = Draw.objects.count()
    active_cycles = Cycle.objects.filter(status='active').count()

    # Recent activities from actual data
    recent_activities = []
    
    # Add recent draws
    for draw in Draw.objects.select_related('winner_user', 'cycle__equb').order_by('-draw_date')[:3]:
        recent_activities.append({
            'title': 'Draw Completed',
            'description': f'{draw.winner_user.full_name} won {draw.amount} ETB in {draw.cycle.equb.name_en}',
            'time': draw.draw_date,
            'status': 'completed',
            'icon': 'fa-trophy'
        })
    
    # Add new equbs
    for equb in Equb.objects.order_by('-created_at')[:2]:
        recent_activities.append({
            'title': 'New Equb Created',
            'description': f'{equb.name_en} with {equb.contribution_amount} ETB contributions',
            'time': equb.created_at,
            'status': 'new',
            'icon': 'fa-layer-group'
        })
    
    # Add large fee collections
    for payout in Payout.objects.filter(fee_amount__gt=1000).order_by('-processed_date')[:2]:
        recent_activities.append({
            'title': 'Platform Fee Collected',
            'description': f'{payout.fee_amount} ETB commission from {payout.draw.cycle.equb.name_en}',
            'time': payout.processed_date,
            'status': 'payment',
            'icon': 'fa-credit-card'
        })
    
    # Sort by time
    recent_activities.sort(key=lambda x: x['time'], reverse=True)
    recent_activities = recent_activities[:5]

    # Generate revenue chart data for different time periods
    # Weekly data (last 7 days)
    revenue_chart_data_week = []
    revenue_chart_labels_week = []
    
    for i in range(6, -1, -1):
        date = today - timedelta(days=i)
        day_fees = Payout.objects.filter(
            processed_date__date=date
        ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
        
        revenue_chart_data_week.append(float(day_fees))
        revenue_chart_labels_week.append(date.strftime("%b %d"))

    # Monthly data (last 30 days)
    revenue_chart_data_month = []
    revenue_chart_labels_month = []
    
    for i in range(29, -1, -1):
        date = today - timedelta(days=i)
        day_fees = Payout.objects.filter(
            processed_date__date=date
        ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
        
        revenue_chart_data_month.append(float(day_fees))
        # Show date only for every 5 days to avoid clutter
        if i % 5 == 0 or i == 29 or i == 0:
            revenue_chart_labels_month.append(date.strftime("%b %d"))
        else:
            revenue_chart_labels_month.append("")

    # Yearly data (last 12 months)
    revenue_chart_data_year = []
    revenue_chart_labels_year = []
    
    for i in range(11, -1, -1):
        month_start = today.replace(day=1) - timedelta(days=i*30)
        month_end = month_start.replace(day=28) + timedelta(days=4)  # Approximate end of month
        
        month_fees = Payout.objects.filter(
            processed_date__gte=month_start,
            processed_date__lte=month_end
        ).aggregate(total=Sum('fee_amount'))['total'] or Decimal('0')
        
        revenue_chart_data_year.append(float(month_fees))
        revenue_chart_labels_year.append(month_start.strftime("%b %Y"))

    context = {
        # Main stats
        'total_users': total_users,
        'active_equbs': active_equbs,
        'total_equbs': total_equbs,
        'revenue_total': revenue_total,
        'pending_payouts_count': pending_payouts_count,
        'notifications_unread': notifications_unread,
        'recent_equbs': recent_equbs,
        'progress_percent': progress_percent,
        
        # Additional stats
        'forming_equbs': forming_equbs,
        'completed_equbs': completed_equbs,
        'new_users_today': new_users_today,
        'new_users_week': new_users_week,
        'new_users_month': new_users_month,
        'revenue_today': revenue_today,
        'revenue_week': revenue_week,
        'revenue_month': revenue_month,
        'upcoming_draws': upcoming_draws,
        'active_memberships': active_memberships,
        'completed_draws': completed_draws,
        'active_cycles': active_cycles,
        'recent_activities': recent_activities,
        'active_tab': 'dashboard',
        
        # Chart data for all time periods
        'revenue_chart_data_week': revenue_chart_data_week,
        'revenue_chart_labels_week': revenue_chart_labels_week,
        'revenue_chart_data_month': revenue_chart_data_month,
        'revenue_chart_labels_month': revenue_chart_labels_month,
        'revenue_chart_data_year': revenue_chart_data_year,
        'revenue_chart_labels_year': revenue_chart_labels_year,
    }
    
    return render(request, 'dashboard.html', context)


from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.utils import timezone
from datetime import timedelta
from .models import User, Membership
import csv
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage


@login_required
def user_management(request):
    """Main user management page - Read Only"""
    # Get search query
    q = request.GET.get('q', '')
    
    # Base queryset
    users = User.objects.all().order_by('-created_at')
    
    # Apply search filter
    if q:
        users = users.filter(
            Q(full_name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone_number__icontains=q) |
            Q(user_region__icontains=q) |
            Q(user_city__icontains=q)
        )
    
    # Apply status filter
    status_filter = request.GET.get('status', '')
    if status_filter == 'verified':
        users = users.filter(is_verified=True)
    elif status_filter == 'unverified':
        users = users.filter(is_verified=False)
    elif status_filter == 'recent':
        thirty_days_ago = timezone.now() - timedelta(days=30)
        users = users.filter(created_at__gte=thirty_days_ago)
    elif status_filter == 'active':
        # Users with active memberships
        active_user_ids = Membership.objects.filter(status='active').values_list('user_id', flat=True).distinct()
        users = users.filter(id__in=active_user_ids)
    
    # Add equb count annotation
    users = users.annotate(
        equb_count=Count('membership', filter=Q(membership__status='active'))
    )
    
    # Improved Pagination with error handling
    paginator = Paginator(users, 10)  # Reduced to 10 users per page for better performance
    
    page_number = request.GET.get('page')
    try:
        page_obj = paginator.get_page(page_number)
    except PageNotAnInteger:
        # If page is not an integer, deliver first page
        page_obj = paginator.page(1)
    except EmptyPage:
        # If page is out of range, deliver last page of results
        page_obj = paginator.page(paginator.num_pages)
    
    # Statistics for the dashboard
    total_users = User.objects.count()
    verified_users = User.objects.filter(is_verified=True).count()
    
    # Monthly active users (users who logged in in the last 30 days)
    thirty_days_ago = timezone.now() - timedelta(days=30)
    monthly_active_users = User.objects.filter(
        last_login_at__gte=thirty_days_ago
    ).count()
    
    # Total memberships
    total_memberships = Membership.objects.filter(status='active').count()
    
    # Calculate percentages
    verified_percentage = round((verified_users / total_users * 100), 1) if total_users > 0 else 0
    monthly_active_percentage = round((monthly_active_users / total_users * 100), 1) if total_users > 0 else 0
    avg_equbs_per_user = round((total_memberships / total_users), 1) if total_users > 0 else 0
    
    # Growth rate (this month vs last month)
    current_month = timezone.now().month
    last_month = current_month - 1 if current_month > 1 else 12
    current_year = timezone.now().year
    last_month_year = current_year if current_month > 1 else current_year - 1
    
    current_month_users = User.objects.filter(
        created_at__month=current_month,
        created_at__year=current_year
    ).count()
    
    last_month_users = User.objects.filter(
        created_at__month=last_month,
        created_at__year=last_month_year
    ).count()
    
    if last_month_users > 0:
        growth_rate = round(((current_month_users - last_month_users) / last_month_users * 100), 1)
    else:
        growth_rate = current_month_users * 100  # If no users last month, growth is 100% per new user
    
    context = {
        'page_obj': page_obj,
        'paginator': paginator,  # Add paginator to context for better control
        'q': q,
        'status_filter': status_filter,  # Add status_filter to context
        'total_users': total_users,
        'verified_users': verified_users,
        'monthly_active_users': monthly_active_users,
        'total_memberships': total_memberships,
        'verified_percentage': verified_percentage,
        'monthly_active_percentage': monthly_active_percentage,
        'avg_equbs_per_user': avg_equbs_per_user,
        'growth_rate': growth_rate,
        'active_tab': 'users',
    }
    
    return render(request, 'users.html', context)

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count, Sum, F
from django.core.paginator import Paginator
from django.utils import timezone
from datetime import timedelta
import json
from .models import Draw, Equb, Cycle, User, Membership
from .tasks import process_draws, emit_draw_started, emit_draw_completed
@csrf_exempt
@require_http_methods(["POST"])
 

def api_create_user(request):
    """API endpoint to create a new user with auto-generated fields"""
    try:
        data = json.loads(request.body)
        
        # Validate required field
        full_name = data.get('full_name', '').strip()
        if not full_name:
            return JsonResponse({
                'success': False,
                'message': 'Full name is required'
            }, status=400)
        
        # Generate unique email
        import uuid
        base_email = f"user_{uuid.uuid4().hex[:8]}@example.com"
        
        # Create user with auto-generated fields
        user = User(
            email=base_email,
            full_name=full_name,
            phone_number=data.get('phone_number', ''),
            user_region=data.get('user_region', ''),
            user_city=data.get('user_city', ''),
            user_zone=data.get('user_zone', ''),
            user_kebele=data.get('user_kebele', ''),
            is_verified=True,
            password=data.get('password', '1234')  # Default plain text password (not hashed)
        )
        
        user.save()
        
        return JsonResponse({
            'success': True,
            'message': 'User created successfully!',
            'user_id': str(user.id),
            'generated_email': user.email
        })
        
    except Exception as e:
        logger.error(f"Error creating user: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error creating user: {str(e)}'
        }, status=400)
@login_required
def draws_page(request):
    """Main draws management page"""
    # Get initial statistics
    total_draws = Draw.objects.count()
    completed_draws = Draw.objects.filter(status='completed').count()
    pending_draws = Draw.objects.filter(status='pending').count()
    
    # Calculate total amount won
    total_amount_won = Draw.objects.aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    # Recent winners
    recent_winners = Draw.objects.select_related(
        'winner_user', 'cycle__equb'
    ).order_by('-draw_date')[:5]

    context = {
        'total_draws': total_draws,
        'completed_draws': completed_draws,
        'pending_draws': pending_draws,
        'total_amount_won': total_amount_won,
        'recent_winners': recent_winners,
        'active_tab': 'draws',
    }
    
    return render(request, 'draws.html', context)
from .tasks import send_payment_reminders

def api_send_payment_reminders(request):
    """API endpoint to send payment reminders for specific equb or all"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            equb_id = data.get('equb_id')
            
            if equb_id:
                # Send for specific equb
                send_payment_reminders.delay(equb_id)
                return JsonResponse({
                    'success': True,
                    'message': f'Payment reminders queued for specific equb'
                })
            else:
                # Send for all active equbs
                send_payment_reminders.delay()
                return JsonResponse({
                    'success': True,
                    'message': 'Payment reminders queued for all active equbs'
                })
                
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error sending payment reminders: {str(e)}'
            }, status=500)
    
    return JsonResponse({'success': False, 'message': 'Method not allowed'}, status=405)

def api_get_unpaid_members(request, equb_id):
    """Get list of unpaid members for a specific equb"""
    try:
        equb = Equb.objects.get(id=equb_id)
        current_round = equb.current_round
        
        # Get unpaid members
        unpaid_members = Membership.objects.filter(
            equb=equb,
            status='active',
            has_won=False,
            is_robot=False
        ).exclude(
            payment__round_number=current_round,
            payment__status='completed'
        ).select_related('user')
        
        members_data = []
        for membership in unpaid_members:
            members_data.append({
                'id': str(membership.user.id),
                'name': membership.user.full_name,
                'email': membership.user.email,
                'phone': membership.user.phone_number,
                'join_date': membership.join_date.isoformat(),
                
            })
        
        return JsonResponse({
            'success': True,
            'equb_name': equb.name_en,
            'current_round': current_round,
            'contribution_amount': float(equb.contribution_amount),
            'next_draw_date': equb.next_draw_date.isoformat() if equb.next_draw_date else None,
            'unpaid_members': members_data,
            'total_unpaid': len(members_data)
        })
        
    except Equb.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Equb not found'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=500)
@require_http_methods(["GET"])
def api_draws_list(request):
    """API endpoint to get paginated and filtered list of draws"""
    # Get query parameters
    page = int(request.GET.get('page', 1))
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    equb_id = request.GET.get('equb_id', '')
    date_range = request.GET.get('date_range', '')
    
    # Base queryset
    draws = Draw.objects.select_related(
        'winner_user', 
        'cycle__equb',
        'equb'
    ).all().order_by('-draw_date')
    
    # Apply filters
    if search:
        draws = draws.filter(
            Q(winner_user__full_name__icontains=search) |
            Q(cycle__equb__name_en__icontains=search) |
            Q(equb__name_en__icontains=search) |
            Q(winner_user__phone_number__icontains=search)
            
        )
    
    if status:
        draws = draws.filter(status=status)
    
    if equb_id:
        draws = draws.filter(
            Q(cycle__equb_id=equb_id) |
            Q(equb_id=equb_id)
        )
    
    if date_range:
        if date_range == 'today':
            today = timezone.now().date()
            draws = draws.filter(draw_date__date=today)
        elif date_range == 'week':
            week_ago = timezone.now() - timedelta(days=7)
            draws = draws.filter(draw_date__gte=week_ago)
        elif date_range == 'month':
            month_ago = timezone.now() - timedelta(days=30)
            draws = draws.filter(draw_date__gte=month_ago)
    
    # Pagination
    paginator = Paginator(draws, 10)  # 10 items per page
    try:
        draws_page = paginator.page(page)
    except:
        draws_page = paginator.page(1)
    
    # Prepare response data
    draws_data = []
    for draw in draws_page:
        draws_data.append({
            'id': draw.id,
            'winner': {
                'id': draw.winner_user.id,
                'name': draw.winner_user.full_name,
                'phone_number': draw.winner_user.phone_number
            },
            'equb': {
                'id': draw.equb.id if draw.equb else draw.cycle.equb.id,
                'name': draw.equb.name_en if draw.equb else draw.cycle.equb.name_en
            },
            'cycle': {
                'id': draw.cycle.id,
                'round_number': draw.cycle.round_number
            },
            'amount': str(draw.amount),
            'draw_date': draw.draw_date.isoformat(),
            'round_number': draw.round_number or draw.cycle.round_number,
            'status': draw.status,
            'created_at': draw.created_at.isoformat()
        })
    
    return JsonResponse({
        'draws': draws_data,
        'total_pages': paginator.num_pages,
        'current_page': page,
        'total_count': paginator.count
    })

@require_http_methods(["GET"])
def api_draw_detail(request, draw_id):
    """API endpoint to get detailed draw information"""
    try:
        draw = get_object_or_404(
            Draw.objects.select_related(
                'winner_user',
                'cycle__equb',
                'equb'
            ),
            id=draw_id
        )
        
        # Get the equb (either from direct relation or through cycle)
        equb = draw.equb if draw.equb else draw.cycle.equb
        
        # Get all participants in the cycle
        participants = Membership.objects.filter(
            equb=equb,
            status='active'
        ).select_related('user')
        
        participants_data = []
        for member in participants:
            # Check if this member paid for the cycle
            paid = Payment.objects.filter(
    membership=member,
    round_number=draw.cycle.round_number,  # if your cycle is identified by round_number
    status='completed'
).exists()
            
            participants_data.append({
                'id': member.id,
                'user_name': member.user.full_name,
                'user_email': member.user.email,
                'has_won': member.has_won,
                'paid_for_round': paid,
                'is_winner': member.user == draw.winner_user
            })
        
        draw_data = {
            'id': draw.id,
            'winner': {
                'id': draw.winner_user.id,
                'name': draw.winner_user.full_name,
                'email': draw.winner_user.email,
                'phone_number': draw.winner_user.phone_number
            },
            'equb': {
                'id': equb.id,
                'name': equb.name_en,
                'contribution_amount': str(equb.contribution_amount)
            },
            'cycle': {
                'id': draw.cycle.id,
                'round_number': draw.cycle.round_number,
                'start_date': draw.cycle.start_date.isoformat(),
                'end_date': draw.cycle.end_date.isoformat() if draw.cycle.end_date else None,
                'total_collected': str(draw.cycle.total_collected)
            },
            'amount': str(draw.amount),
            'draw_date': draw.draw_date.isoformat(),
            'round_number': draw.round_number or draw.cycle.round_number,
            'status': draw.status,
            'participants': participants_data,
            'total_participants': len(participants_data),
            'eligible_participants': len([p for p in participants_data if p['paid_for_round']]),
            'created_at': draw.created_at.isoformat()
        }
        
        return JsonResponse({
            'success': True,
            'draw': draw_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching draw details: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_manual_draw(request, equb_id):
    """API endpoint to manually trigger a draw for an equb"""
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        
        # Check if equb is active
        if equb.status != 'active':
            return JsonResponse({
                'success': False,
                'message': f'Cannot conduct draw for equb with status: {equb.status}'
            }, status=400)
        
        # Get current active cycle
        current_cycle = equb.cycles.filter(status='active').first()
        if not current_cycle:
            return JsonResponse({
                'success': False,
                'message': 'No active cycle found for this equb'
            }, status=400)
        
        # Check if there are eligible members
        eligible_members = current_cycle.get_eligible_members()
        if not eligible_members.exists():
            return JsonResponse({
                'success': False,
                'message': 'No eligible members found for draw (all have either won or not paid)'
            }, status=400)
        
        # Emit draw started event
        emit_draw_started(equb.id)
        
        # Conduct the draw
        draw = current_cycle.conduct_draw()
        
        if draw:
            # Emit draw completed event
            emit_draw_completed(
                equb.id,
                draw.winner_user.full_name,
                draw.amount,
                current_cycle.round_number,
                draw.id
            )
            
            return JsonResponse({
                'success': True,
                'message': f'Draw completed successfully! Winner: {draw.winner_user.full_name}',
                'draw_id': draw.id,
                'winner': {
                    'name': draw.winner_user.full_name,
                    'email': draw.winner_user.email
                },
                'amount': str(draw.amount),
                'round_number': current_cycle.round_number
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'Draw failed - no winner selected'
            }, status=400)
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error conducting draw: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_draw_stats(request):
    """API endpoint to get draw statistics for charts"""
    # Total draws by month (last 6 months)
    six_months_ago = timezone.now() - timedelta(days=180)
    monthly_stats = Draw.objects.filter(
        draw_date__gte=six_months_ago
    ).extra({
        'month': "EXTRACT(month FROM draw_date)",
        'year': "EXTRACT(year FROM draw_date)"
    }).values('year', 'month').annotate(
        count=Count('id'),
        total_amount=Sum('amount')
    ).order_by('year', 'month')
    
    # Winners distribution (top winners)
    top_winners = User.objects.filter(
        draw_winner__isnull=False
    ).annotate(
        win_count=Count('draw_winner'),
        total_won=Sum('draw_winner__amount')
    ).order_by('-total_won')[:10]
    
    top_winners_data = []
    for winner in top_winners:
        top_winners_data.append({
            'name': winner.full_name,
            'win_count': winner.win_count,
            'total_won': float(winner.total_won or 0)
        })
    
    # Equb performance (top equbs by draw count)
    top_equbs = Equb.objects.filter(
        status='active'
    ).annotate(
        draw_count=Count('draws'),
        total_payout=Sum('draws__amount')
    ).order_by('-total_payout')[:10]
    
    top_equbs_data = []
    for equb in top_equbs:
        top_equbs_data.append({
            'name': equb.name_en,
            'draw_count': equb.draw_count,
            'total_payout': float(equb.total_payout or 0)
        })
    
    data = {
        'monthly_stats': list(monthly_stats),
        'top_winners': top_winners_data,
        'top_equbs': top_equbs_data,
    }
    
    return JsonResponse({
        'success': True,
        'stats': data
    })

# In views.py

def api_upcoming_draws_2(request):
    """Get equbs with draws happening in 2 days or less"""
    try:
        from datetime import timedelta
        from django.utils import timezone
        from django.db.models import Count, Q
        
        now = timezone.now()
        two_days_later = now + timedelta(days=2)
        
        # Get active equbs with draws in the next 2 days
        upcoming_equbs = Equb.objects.filter(
            status='active',
            next_draw_date__gte=now,
            next_draw_date__lte=two_days_later
        ).order_by('next_draw_date')
        
        upcoming_draws = []
        
        for equb in upcoming_equbs:
            # Calculate days left
            if equb.next_draw_date:
                days_left = (equb.next_draw_date.date() - now.date()).days
                if days_left < 0:
                    continue  # Skip if already passed
            else:
                continue
            
            # Get total active members
            total_members = equb.memberships.filter(status='active').count()
            
            # Get paid members for current round
            paid_memberships = Payment.objects.filter(
                membership__equb=equb,
                round_number=equb.current_round,
                status='completed'
            ).values('membership').distinct().count()
            
            unpaid_members = total_members - paid_memberships
            
            upcoming_draws.append({
                'equb_id': str(equb.id),
                'equb_name': equb.name_en,
                'current_round': equb.current_round,
                'contribution_amount': float(equb.contribution_amount),
                'next_draw_date': equb.next_draw_date.isoformat() if equb.next_draw_date else None,
                'next_draw_date_formatted': equb.next_draw_date.strftime("%B %d, %Y %I:%M %p") if equb.next_draw_date else None,
                'days_left': days_left,
                'total_members': total_members,
                'paid_members': paid_memberships,
                'unpaid_members': unpaid_members
            })
        
        return JsonResponse({
            'success': True,
            'upcoming_draws': upcoming_draws
        })
        
    except Exception as e:
        logger.error(f"Error getting upcoming draws: {e}")
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)

@require_http_methods(["GET"])
def api_upcoming_draws(request):
    """API endpoint to get upcoming draws"""
    upcoming_draws = Equb.objects.filter(
        status='active',
        next_draw_date__isnull=False,
        next_draw_date__gte=timezone.now()
    ).order_by('next_draw_date')[:10]
    
    draws_data = []
    for equb in upcoming_draws:
        current_cycle = equb.cycles.filter(status='active').first()
        eligible_count = 0
        if current_cycle:
            eligible_count = current_cycle.get_eligible_members().count()
        
        draws_data.append({
            'equb_id': equb.id,
            'equb_name': equb.name_en,
            'next_draw_date': equb.next_draw_date.isoformat(),
            'current_round': equb.current_round,
            'total_rounds': equb.total_rounds,
            'contribution_amount': str(equb.contribution_amount),
            'eligible_members': eligible_count,
            'total_members': equb.get_active_members_count()
        })
    
    return JsonResponse({
        'success': True,
        'upcoming_draws': draws_data
    })

@csrf_exempt
@require_http_methods(["POST"])
def api_process_scheduled_draws(request):
    """API endpoint to manually trigger scheduled draws processing"""
    try:
        # Call the Celery task synchronously for immediate processing
        result = process_draws.delay()
        
        # Wait for result (for immediate feedback in admin)
        draw_result = result.get(timeout=30)
        
        return JsonResponse({
            'success': True,
            'message': f'Scheduled draws processed: {draw_result}'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error processing scheduled draws: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_export_draws(request):
    """API endpoint to export draws data"""
    import csv
    from django.http import HttpResponse
    
    # Get filters from request
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    date_range = request.GET.get('date_range', '')
    
    draws = Draw.objects.select_related(
        'winner_user', 'cycle__equb', 'equb'
    ).all().order_by('-draw_date')
    
    # Apply filters
    if search:
        draws = draws.filter(
            Q(winner_user__full_name__icontains=search) |
            Q(cycle__equb__name_en__icontains=search)
        )
    
    if status:
        draws = draws.filter(status=status)
    
    if date_range == 'today':
        today = timezone.now().date()
        draws = draws.filter(draw_date__date=today)
    elif date_range == 'week':
        week_ago = timezone.now() - timedelta(days=7)
        draws = draws.filter(draw_date__gte=week_ago)
    elif date_range == 'month':
        month_ago = timezone.now() - timedelta(days=30)
        draws = draws.filter(draw_date__gte=month_ago)
    
    # Create CSV response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="draws_export.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'Draw ID', 'Equb Name', 'Round Number', 'Winner Name', 
        'Winner Email', 'Amount Won', 'Draw Date', 'Status'
    ])
    
    for draw in draws:
        equb_name = draw.equb.name_en if draw.equb else draw.cycle.equb.name_en
        round_number = draw.round_number or draw.cycle.round_number
        
        writer.writerow([
            draw.id,
            equb_name,
            round_number,
            draw.winner_user.full_name,
            draw.winner_user.email,
            float(draw.amount),
            draw.draw_date.strftime('%Y-%m-%d %H:%M'),
            draw.status
        ])
    
    return response

@login_required
def get_user_details(request, user_id):
    """API endpoint to get user details for modal"""
    try:
        user = User.objects.get(id=user_id)
        
        # Get user's active memberships
        active_memberships = Membership.objects.filter(
            user=user, 
            status='active'
        ).select_related('equb')
        
        # Get user's transaction history (last 5)
        from .models import Transaction
        recent_transactions = Transaction.objects.filter(
            user=user
        ).order_by('-timestamp')[:5]
        
        user_data = {
            'id': user.id,
            'full_name': user.full_name,
            'email': user.email,
            'phone_number': user.phone_number,
            'is_verified': user.is_verified,
            'language_pref': user.language_pref,
            'user_region': user.user_region,
            'user_zone': user.user_zone,
            'user_city': user.user_city,
            'user_kebele': user.user_kebele,
            'created_at': user.created_at.isoformat() if user.created_at else None,
            'last_login_at': user.last_login_at.isoformat() if user.last_login_at else None,
            'equb_count': active_memberships.count(),
            'active_memberships': [
                {
                    'equb_name': membership.equb.name_en,
                    'equb_id': membership.equb.id,
                    'join_date': membership.join_date.isoformat(),
                    'has_won': membership.has_won
                }
                for membership in active_memberships
            ],
            'recent_transactions': [
                {
                    'type': transaction.type,
                    'amount': float(transaction.amount),
                    'status': transaction.status,
                    'timestamp': transaction.timestamp.isoformat(),
                    'description': transaction.description
                }
                for transaction in recent_transactions
            ]
        }
        
        return JsonResponse(user_data)
    
    except User.DoesNotExist:
        return JsonResponse({'error': 'User not found'}, status=404)

@login_required
def verify_user(request, user_id):
    """Verify a user account"""
    if request.method == 'POST':
        try:
            user = User.objects.get(id=user_id)
            user.is_verified = True
            user.save()
            
            return JsonResponse({'success': True, 'message': 'User verified successfully'})
        
        except User.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'User not found'})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})

@login_required
def export_users(request):
    """Export users to CSV"""
    # Get filters from request
    q = request.GET.get('q', '')
    status_filter = request.GET.get('status', '')
    
    users = User.objects.all().order_by('-created_at')
    
    # Apply filters
    if q:
        users = users.filter(
            Q(full_name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone_number__icontains=q)
        )
    
    if status_filter == 'verified':
        users = users.filter(is_verified=True)
    elif status_filter == 'unverified':
        users = users.filter(is_verified=False)
    
    # Create CSV response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="users_export.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'ID', 'Full Name', 'Email', 'Phone Number', 
        'Verified', 'Region', 'City', 'Zone', 'Kebele',
        'Language', 'Last Login', 'Created At', 'Equb Memberships'
    ])
    
    for user in users:
        equb_count = Membership.objects.filter(user=user, status='active').count()
        writer.writerow([
            user.id,
            user.full_name,
            user.email,
            user.phone_number or '',
            'Yes' if user.is_verified else 'No',
            user.user_region or '',
            user.user_city or '',
            user.user_zone or '',
            user.user_kebele or '',
            user.language_pref,
            user.last_login_at.strftime('%Y-%m-%d %H:%M') if user.last_login_at else '',
            user.created_at.strftime('%Y-%m-%d %H:%M') if user.created_at else '',
            equb_count
        ])
    
    return response


# views.py
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count, Sum
from django.core.paginator import Paginator
import json
from .models import Equb, Category, Organization, AdminUser, Membership, User, Cycle

def equbs_page(request):
    """
    Main view that renders the equbs.html template
    All operations will be handled via API calls
    """
    # Get initial statistics for the dashboard
    total_equbs = Equb.objects.count()
    total_users = User.objects.count()
    active_equbs = Equb.objects.filter(status='active').count()
    forming_equbs = Equb.objects.filter(status='forming').count()
    
    # Calculate total pot value
    total_pot_value = 0
    for equb in Equb.objects.filter(status='active'):
        total_pot_value += float(equb.contribution_amount * equb.max_participants)
    
    context = {
        'total_equbs': total_equbs,
        'total_users': total_users,
        'active_equbs': active_equbs,
        'forming_equbs': forming_equbs,
        'total_pot_value': total_pot_value,
        'active_tab': 'equbs',
    }
    
    return render(request, 'equbs.html', context)

# Add this to views.py after the existing equb API endpoints

@csrf_exempt
@require_http_methods(["POST"])
def api_equb_edit(request, equb_id):
    """
    API endpoint to edit an existing equb
    """
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        data = json.loads(request.body)
        
        # Update basic fields
        updatable_fields = ['name_en', 'name_am', 'name_or', 'name_ti', 'description', 
                           'contribution_amount', 'frequency', 'max_participants', 'status','fee_percentage']
        
        for field in updatable_fields:
            if field in data:
                setattr(equb, field, data[field])
        
        # Update category if provided
        if 'category_id' in data:
            if data['category_id']:
                equb.equb_type_id = data['category_id']
            else:
                equb.equb_type = None
        
        # Update organization if provided
        if 'organization_id' in data:
            if data['organization_id']:
                equb.organization_id = data['organization_id']
            else:
                equb.organization = None
        
        # Update start date if provided
        if 'start_date' in data and data['start_date']:
            try:
                dt = parse_datetime(data['start_date'])
                if dt:
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt, timezone.get_current_timezone())
                    equb.start_date = dt
            except Exception as e:
                print(f"Error parsing start_date: {e}")
                equb.start_date = data['start_date']
        
        # Update next draw date if provided
        if 'next_draw_date' in data and data['next_draw_date']:
            try:
                dt = parse_datetime(data['next_draw_date'])
                if dt:
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt, timezone.get_current_timezone())
                    equb.next_draw_date = dt
            except Exception as e:
                print(f"Error parsing next_draw_date: {e}")
                equb.next_draw_date = data['next_draw_date']
        
        # Update first draw date if provided
        if 'first_draw_date' in data and data['first_draw_date']:
            try:
                dt = parse_datetime(data['first_draw_date'])
                if dt:
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt, timezone.get_current_timezone())
                    equb.first_draw_date = dt
            except Exception as e:
                print(f"Error parsing first_draw_date: {e}")
                equb.first_draw_date = data['first_draw_date']
        
        equb.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Equb updated successfully!'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating equb: {str(e)}'
        }, status=400)
import csv
import json
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Q

def api_equbs_export(request):
    """Export selected equbs to CSV"""
    try:
        # Get selected equb IDs from request
        data = json.loads(request.body)
        equb_ids = data.get('equb_ids', [])
        
        if not equb_ids:
            return HttpResponse(
                json.dumps({'success': False, 'message': 'No equbs selected'}),
                content_type='application/json',
                status=400
            )
        
        # Get equbs
        from .models import Equb
        equbs = Equb.objects.filter(id__in=equb_ids).select_related(
            'admin_user', 'equb_type', 'organization'
        ).prefetch_related('memberships')
        
        # Create CSV response
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="equbs_export_{timezone.now().strftime("%Y%m%d_%H%M%S")}.csv"'
        
        writer = csv.writer(response)
        
        # Write headers
        writer.writerow([
            'Equb ID',
            'Name (English)',
            'Name (Amharic)', 
            'Name (Oromo)',
            'Name (Tigrinya)',
            'Category',
            'Organization',
            'Admin User',
            'Contribution Amount (Birr)',
            'Max Participants',
            'Current Members',
            'Frequency',
            'Status',
            'Fee Percentage (%)',
            'Start Date',
            'First Draw Date',
            'Next Draw Date',
            'Current Round',
            'Total Rounds',
            'Invite Code',
            'Created At'
        ])
        
        # Write data
        for equb in equbs:
            current_members = equb.memberships.filter(status='active').count()
            
            writer.writerow([
                str(equb.id),
                equb.name_en or '',
                equb.name_am or '',
                equb.name_or or '',
                equb.name_ti or '',
                equb.equb_type.name_en if equb.equb_type else '',
                equb.organization.name if equb.organization else '',
                equb.admin_user.email,
                float(equb.contribution_amount),
                equb.max_participants,
                current_members,
                equb.frequency,
                equb.status,
                float(equb.fee_percentage),
                equb.start_date.strftime('%Y-%m-%d %H:%M:%S') if equb.start_date else '',
                equb.first_draw_date.strftime('%Y-%m-%d %H:%M:%S') if equb.first_draw_date else '',
                equb.next_draw_date.strftime('%Y-%m-%d %H:%M:%S') if equb.next_draw_date else '',
                equb.current_round,
                equb.total_rounds,
                equb.invite_code,
                equb.created_at.strftime('%Y-%m-%d %H:%M:%S') if equb.created_at else ''
            ])
        
        return response
        
    except json.JSONDecodeError:
        return HttpResponse(
            json.dumps({'success': False, 'message': 'Invalid JSON data'}),
            content_type='application/json',
            status=400
        )
    except Exception as e:
        return HttpResponse(
            json.dumps({'success': False, 'message': f'Export failed: {str(e)}'}),
            content_type='application/json',
            status=500
        )
@require_http_methods(["GET"])
def api_equbs_list(request):
    """
    API endpoint to get paginated and filtered list of equbs
    """
    # Get query parameters
    page = int(request.GET.get('page', 1))
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    category = request.GET.get('category', '')
    frequency = request.GET.get('frequency', '')
    organization = request.GET.get('organization', '')
    # Support Django-style isnull filter passed from frontend: category__isnull=true
    category_isnull = request.GET.get('category__isnull', '')
    
    # Base queryset
    equbs = Equb.objects.select_related('admin_user', 'equb_type', 'organization').all()
    
    # Apply filters
    if search:
        equbs = equbs.filter(
            Q(name_en__icontains=search) |
            Q(name_am__icontains=search) |
            Q(description__icontains=search)
        )
    
    if status:
        equbs = equbs.filter(status=status)
    
    # Filter by frequency if provided
    if frequency:
        equbs = equbs.filter(frequency=frequency)

    # Filter by organization (equbs that belong to an organization)
    if organization:
        try:
            org_id = int(organization)
            equbs = equbs.filter(organization_id=org_id)
        except ValueError:
            pass

    # If frontend requested categories that are null (uncategorized for organization equbs)
    if category_isnull.lower() == 'true':
        equbs = equbs.filter(equb_type__isnull=True)
    elif category:
        # Normal category filter by id
        try:
            cat_id = int(category)
            equbs = equbs.filter(equb_type_id=cat_id)
        except ValueError:
            pass
    
    # Pagination
    paginator = Paginator(equbs, 10)  # 10 items per page
    try:
        equbs_page = paginator.page(page)
    except:
        equbs_page = paginator.page(1)
    
    # Prepare response data
    equbs_data = []
    for equb in equbs_page:
        active_members = equb.memberships.filter(status='active').count()
        equbs_data.append({
            'id': equb.id,
            'name': equb.name_en,
            'name_am': equb.name_am,
            'name_or': equb.name_or,
            'name_ti': equb.name_ti,
            'description': equb.description,
            'admin_user': {
                'id': equb.admin_user.id,
                'name': equb.admin_user.full_name,
                'email': equb.admin_user.email
            },
            'category': {
                'id': equb.equb_type.id if equb.equb_type else None,
                'name': equb.equb_type.name_en if equb.equb_type else None
            },
            'organization': {
                'id': equb.organization.id if equb.organization else None,
                'name': equb.organization.name if equb.organization else None
            },
            'contribution_amount': str(equb.contribution_amount),
            'frequency': equb.frequency,  # Include frequency
            'status': equb.status,
            'max_participants': equb.max_participants,
            'current_members_count': active_members,
            'current_round': equb.current_round,
            'total_rounds': equb.total_rounds,
            'invite_code': equb.invite_code,
            'next_draw_date': equb.next_draw_date.isoformat() if equb.next_draw_date else None,
            'first_draw_date': equb.first_draw_date.isoformat() if equb.first_draw_date else None,
            'created_at': equb.created_at.isoformat(),
        })
    
    return JsonResponse({
        'equbs': equbs_data,
        'total_pages': paginator.num_pages,
        'current_page': page,
        'total_count': paginator.count
    })
@require_http_methods(["GET"])
def api_equbs_active(request):
    """API endpoint to get active equbs for manual selection"""
    try:
        equbs = Equb.objects.filter(
            status='active'
        ).select_related('admin_user', 'equb_type').order_by('name_en')
        
        equbs_data = []
        for equb in equbs:
            equbs_data.append({
                'id': equb.id,
                'name': equb.name_en,
                'frequency': equb.frequency,
                'current_round': equb.current_round,
                'max_participants': equb.max_participants,
                'contribution_amount': str(equb.contribution_amount),
                'admin_user': {
                    'name': equb.admin_user.full_name,
                    'email': equb.admin_user.email
                }
            })
        
        return JsonResponse({
            'success': True,
            'equbs': equbs_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error loading active equbs: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_equb_eligible_members(request, equb_id):
    """API endpoint to get eligible members for manual winner selection"""
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        
        # Get current active cycle
        current_cycle = equb.cycles.filter(status='active').first()
        if not current_cycle:
            return JsonResponse({
                'success': False,
                'message': 'No active cycle found for this equb'
            }, status=400)
        
        # Get eligible members using the cycle's method
        eligible_members = current_cycle.get_eligible_members().select_related('user')
        
        members_data = []
        for membership in eligible_members:
            members_data.append({
                'id': str(membership.id),
                'full_name': membership.user.full_name,
                'email': membership.user.email,
                'phone_number': membership.user.phone_number or 'N/A',
                'join_date': membership.join_date.isoformat(),
                'has_won': membership.has_won,
                'participant_code': membership.participant_code
            })
        
        return JsonResponse({
            'success': True,
            'members': members_data,
            'total_eligible': len(members_data),
            'current_round': current_cycle.round_number
        })
        
    except Exception as e:
        logger.error(f"Error loading eligible members for equb {equb_id}: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error loading eligible members: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_equb_preselected_winners(request, equb_id):
    """API endpoint to save preselected winners for an equb"""
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        data = json.loads(request.body)
        winners = data.get('winners', [])
        equb_type = data.get('equb_type', 'weekly')  # daily, weekly, monthly
        
        # Get current active cycle
        current_cycle = equb.cycles.filter(status='active').first()
        if not current_cycle:
            return JsonResponse({
                'success': False,
                'message': 'No active cycle found for this equb'
            }, status=400)
        
        with transaction.atomic():
            if equb_type == 'daily':
                # For daily equb - save 7 winners with order
                if len(winners) != 7:
                    return JsonResponse({
                        'success': False,
                        'message': 'Daily equb requires exactly 7 winners'
                    }, status=400)
                
                # Clear existing preselected winners for this cycle
                PreselectedDailyWinner.objects.filter(cycle=current_cycle).delete()
                
                # Save new winners
                for winner_data in winners:
                    membership = get_object_or_404(Membership, id=winner_data['member_id'])
                    PreselectedDailyWinner.objects.create(
                        cycle=current_cycle,
                        membership=membership,
                        order=winner_data['order']
                    )
                
                message = f"7 winners preselected for daily equb (Round {current_cycle.round_number})"
                
            else:
                # For weekly/monthly equb - save single winner
                if len(winners) != 1:
                    return JsonResponse({
                        'success': False,
                        'message': f'{equb_type.capitalize()} equb requires exactly 1 winner'
                    }, status=400)
                
                membership = get_object_or_404(Membership, id=winners[0]['member_id'])
                current_cycle.preselected_winner = membership
                current_cycle.save()
                
                message = f"Winner preselected for {equb_type} equb (Round {current_cycle.round_number})"
            
           
            
            return JsonResponse({
                'success': True,
                'message': message,
                'winners_count': len(winners),
                'round_number': current_cycle.round_number
            })
            
    except Exception as e:
        logger.error(f"Error saving preselected winners for equb {equb_id}: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error saving preselected winners: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_equb_preselected_winners_list(request, equb_id):
    """API endpoint to get current preselected winners for an equb"""
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        
        # Get current active cycle
        current_cycle = equb.cycles.filter(status='active').first()
        if not current_cycle:
            return JsonResponse({
                'success': False,
                'message': 'No active cycle found for this equb'
            }, status=400)
        
        winners_data = []
        
        if equb.frequency == 'daily':
            # Get daily preselected winners
            preselected_winners = PreselectedDailyWinner.objects.filter(
                cycle=current_cycle
            ).select_related('membership__user').order_by('order')
            
            for winner in preselected_winners:
                winners_data.append({
                    'order': winner.order,
                    'member_id': str(winner.membership.id),
                    'full_name': winner.membership.user.full_name,
                    'email': winner.membership.user.email
                })
        else:
            # Get single preselected winner for weekly/monthly
            if current_cycle.preselected_winner:
                winner = current_cycle.preselected_winner
                winners_data.append({
                    'order': 1,
                    'member_id': str(winner.id),
                    'full_name': winner.user.full_name,
                    'email': winner.user.email
                })
        
        return JsonResponse({
            'success': True,
            'winners': winners_data,
            'equb_type': equb.frequency,
            'round_number': current_cycle.round_number
        })
        
    except Exception as e:
        logger.error(f"Error loading preselected winners for equb {equb_id}: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error loading preselected winners: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_equb_create(request):
    """
    API endpoint to create a new equb
    """
    try:
        data = json.loads(request.body)
        
        # Validate required fields
        required_fields = ['name_en', 'contribution_amount', 'frequency', 'max_participants', 'start_date','fee_percentage']
        for field in required_fields:
            if not data.get(field):
                return JsonResponse({
                    'success': False,
                    'message': f'Missing required field: {field}'
                }, status=400)
        
        # Create equb with all fields
        equb = Equb(
            name_en=data['name_en'],
            name_am=data.get('name_am', ''),
            name_or=data.get('name_or', ''),
            name_ti=data.get('name_ti', ''),
            description=data.get('description', ''),
            contribution_amount=Decimal(str(data['contribution_amount'])),
            frequency=data['frequency'],
            max_participants=data['max_participants'],
            start_date=data['start_date'],
            admin_user=request.user,
            status=data.get('status', 'forming'),
            fee_percentage=Decimal(str(data.get('fee_percentage', '2.00')))
        )
        
        # Set category if provided (validate FK exists)
        if 'category_id' in data and data.get('category_id') not in (None, ''):
            from .models import Category
            category_id = data['category_id']
            # no int conversion - support UUIDs
            if not Category.objects.filter(id=category_id).exists():
                return JsonResponse({
                    'success': False,
                    'message': 'Invalid category selected. Please select a valid equb type.'
                }, status=400)
            equb.equb_type_id = category_id
        
        # Set organization if provided (validate FK exists)
        if 'organization_id' in data and data.get('organization_id') not in (None, ''):
            from .models import Organization
            organization_id = data['organization_id']
            if not Organization.objects.filter(id=organization_id).exists():
                return JsonResponse({
                    'success': False,
                    'message': 'Invalid organization selected. Please choose a valid organization or leave blank.'
                }, status=400)
            equb.organization_id = organization_id
        
        # Set first draw date if provided
        if data.get('first_draw_date'):
            try:
                dt = parse_datetime(data['first_draw_date'])
                if dt:
                    if timezone.is_naive(dt):
                        dt = timezone.make_aware(dt, timezone.get_current_timezone())
                    equb.first_draw_date = dt
            except Exception as e:
                print(f"Error parsing first_draw_date: {e}")
                # Fallback: assign raw value
                equb.first_draw_date = data['first_draw_date']
        
        equb.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Equb created successfully!',
            'equb_id': equb.id
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error creating equb: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["PUT"])
def api_equb_update(request, equb_id):
    """
    API endpoint to update an existing equb
    """
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        data = json.loads(request.body)
        
        # Update fields
        updatable_fields = ['name_en', 'name_am', 'name_or', 'name_ti', 'description', 
                           'contribution_amount', 'frequency', 'max_participants']
        
        for field in updatable_fields:
            if field in data:
                setattr(equb, field, data[field])
        
        if 'category_id' in data:
            if data['category_id'] in (None, ''):
                equb.equb_type = None
            else:
                from .models import Category
                category_id = data['category_id']
                if not Category.objects.filter(id=category_id).exists():
                    return JsonResponse({
                        'success': False,
                        'message': 'Invalid category selected.'
                    }, status=400)
                equb.equb_type_id = category_id
        
        if 'organization_id' in data:
            if data['organization_id'] in (None, ''):
                equb.organization = None
            else:
                from .models import Organization
                organization_id = data['organization_id']
                if not Organization.objects.filter(id=organization_id).exists():
                    return JsonResponse({
                        'success': False,
                        'message': 'Invalid organization selected.'
                    }, status=400)
                equb.organization_id = organization_id
        
        equb.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Equb updated successfully!'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating equb: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_equb_update_status(request, equb_id):
    """
    API endpoint to update equb status
    """
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        data = json.loads(request.body)
        new_status = data.get('status')
        
        if new_status not in dict(Equb.STATUS_CHOICES):
            return JsonResponse({
                'success': False,
                'message': 'Invalid status'
            }, status=400)
        
        # Special handling for activation
        if new_status == 'active' and equb.status == 'forming':
            active_members = equb.memberships.filter(status='active').count()
            if active_members < equb.max_participants:
                return JsonResponse({
                    'success': False,
                    'message': f'Cannot activate equb. Need {equb.max_participants} members, but only {active_members} are active.'
                }, status=400)
            
            if not equb.activate_equb():
                return JsonResponse({
                    'success': False,
                    'message': 'Failed to activate equb'
                }, status=400)
        else:
            equb.status = new_status
            equb.save()
        
        return JsonResponse({
            'success': True,
            'message': f'Equb status updated to {new_status}'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating equb status: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_equb_detail(request, equb_id):
    """
    API endpoint to get detailed equb information
    """
    try:
        equb = get_object_or_404(
            Equb.objects.select_related('admin_user', 'equb_type', 'organization'),
            id=equb_id
        )
        
        # Get active members
        active_members = equb.memberships.filter(status='active').select_related('user')
        members_data = []
        for membership in active_members:
            members_data.append({
                'id': membership.id,
                'user_id': membership.user.id,
                'user_name': membership.user.full_name,
                'user_email': membership.user.email,
                'join_date': membership.join_date.isoformat(),
                'has_won': membership.has_won,
                'participant_code': membership.participant_code
            })
        
        # Get current cycle
        current_cycle = equb.cycles.filter(status='active').first()
        current_cycle_data = None
        if current_cycle:
            current_cycle_data = {
                'id': current_cycle.id,
                'round_number': current_cycle.round_number,
                'start_date': current_cycle.start_date.isoformat(),
                'total_collected': str(current_cycle.total_collected)
            }
        
        equb_data = {
            'id': equb.id,
            'name_en': equb.name_en,
            'name_am': equb.name_am,
            'name_or': equb.name_or,
            'name_ti': equb.name_ti,
            'description': equb.description,
            'contribution_amount': str(equb.contribution_amount),
            'frequency': equb.frequency,
            'status': equb.status,
            'max_participants': equb.max_participants,
            'current_round': equb.current_round,
            'total_rounds': equb.total_rounds,
            'invite_code': equb.invite_code,
            'fee_percentage':equb.fee_percentage,
                'next_draw_date': equb.next_draw_date.isoformat() if equb.next_draw_date else None,
                'first_draw_date': equb.first_draw_date.isoformat() if equb.first_draw_date else None,
            'created_at': equb.created_at.isoformat(),
            'admin_user': {
                'id': equb.admin_user.id,
                'name': equb.admin_user.full_name,
                'email': equb.admin_user.email
            },
            'category': {
                'id': equb.equb_type.id if equb.equb_type else None,
                'name': equb.equb_type.name_en if equb.equb_type else None
            },
            'organization': {
                'id': equb.organization.id if equb.organization else None,
                'name': equb.organization.name if equb.organization else None
            },
            'members': members_data,
            'current_cycle': current_cycle_data,
            'active_members_count': len(members_data)
        }
        
        return JsonResponse({
            'success': True,
            'equb': equb_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching equb details: {str(e)}'
        }, status=400)



@require_http_methods(["GET"])
def api_categories(request):
    """
    API endpoint to get all categories
    """
    categories = Category.objects.all()
    categories_data = []
    
    for category in categories:
        categories_data.append({
            'id': category.id,
            'name_en': category.name_en,
            'name_am': category.name_am,
            'name_or': category.name_or,
            'name_ti': category.name_ti,
            'icon': category.icon
        })
    
    return JsonResponse({
        'success': True,
        'categories': categories_data
    })

@require_http_methods(["GET"])
def api_organizations(request):
    """
    API endpoint to get all organizations
    """
    organizations = Organization.objects.filter(is_active=True).annotate(
        active_equbs_count=Count('equbs', filter=Q(equbs__status='active'))
    )
    organizations_data = []
    
    for org in organizations:
        organizations_data.append({
            'id': org.id,
            'name': org.name,
            'code': org.code,
            'description': org.description,
            'active_equbs_count': org.active_equbs_count
        })
    
    return JsonResponse({
        'success': True,
        'organizations': organizations_data
    })

@csrf_exempt
@require_http_methods(["POST"])
def api_category_create(request):
    """
    API endpoint to create a new category
    """
    try:
        data = json.loads(request.body)
        
        category = Category(
            name_en=data['name_en'],
            name_am=data.get('name_am', ''),
            name_or=data.get('name_or', ''),
            name_ti=data.get('name_ti', ''),
            icon=data.get('icon', 'fas fa-folder')
        )
        
        category.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Category created successfully!',
            'category_id': category.id
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error creating category: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_organization_create(request):
    """
    API endpoint to create a new organization with logo upload
    """
    try:
        # Handle multipart form data
        name = request.POST.get('name')
        description = request.POST.get('description', '')
        is_active = request.POST.get('is_active', 'true').lower() == 'true'
        logo = request.FILES.get('logo')
        
        if not name:
            return JsonResponse({
                'success': False,
                'message': 'Organization name is required'
            }, status=400)
        
        # Create organization
        organization = Organization(
            name=name,
            description=description,
            is_active=is_active
        )
        
        # Handle logo upload
        if logo:
            # Validate logo file type
            allowed_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif']
            if logo.content_type not in allowed_types:
                return JsonResponse({
                    'success': False,
                    'message': 'Invalid image format. Please upload JPEG, PNG, or GIF.'
                }, status=400)
            
            # Validate file size (5MB)
            if logo.size > 5 * 1024 * 1024:
                return JsonResponse({
                    'success': False,
                    'message': 'Image size must be less than 5MB'
                }, status=400)
            
            organization.logo = logo
        
        organization.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Organization created successfully!',
            'organization_id': organization.id
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error creating organization: {str(e)}'
        }, status=400)
@require_http_methods(["GET"])
def api_equb_stats(request):
    """
    API endpoint to get equb statistics for charts
    """
    # Build category data manually to group organizations as one
    category_data = {}
    
    # Count by category (excluding organization equbs)
    for category in Category.objects.all():
        count = Equb.objects.filter(
            equb_type=category,
            organization__isnull=True  # Only count non-organization equbs for categories
        ).count()
        if count > 0:
            category_data[category.name_en] = count
    
    # Count all organization equbs as one category
    org_count = Equb.objects.filter(organization__isnull=False).count()
    if org_count > 0:
        category_data['Organizations'] = org_count
    
    # Count uncategorized (no category AND no organization)
    uncategorized_count = Equb.objects.filter(
        equb_type__isnull=True,
        organization__isnull=True
    ).count()
    if uncategorized_count > 0:
        category_data['Uncategorized'] = uncategorized_count
    
    # Convert to list format for chart
    combined_categories = [
        {'name_en': name, 'equb_count': count}
        for name, count in category_data.items()
    ]
    
    # Status distribution
    status_stats = Equb.objects.values('status').annotate(
        count=Count('id')
    )
    
    data = {
        'categories': combined_categories,
        'status': list(status_stats),
    }
    
    return JsonResponse({
        'success': True,
        'stats': data
    })
# Add to views.py

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count, Sum
from django.core.paginator import Paginator
from django.utils import timezone
from datetime import timedelta
import json
from .models import Notification, User, Equb
from .services import NotificationService


@login_required
def notifications_page(request):
    """Main notifications management page"""

    # Dashboard statistics
    total_notifications = Notification.objects.count()
    unread_notifications = Notification.objects.filter(is_read=False).count()
    sms_notifications = Notification.objects.filter(channel__in=['sms', 'both']).count()
    failed_sms = Notification.objects.filter(sms_status='failed').count()

    # Recent notifications for the table (limit 50)
    recent_notifications = (
        Notification.objects
        .select_related('user', 'related_equb')
        .order_by('-created_at')[:50]
    )

    # Precompute language-aware message for recent notifications
    for notif in recent_notifications:
        user_lang = notif.user.language_pref or 'en'
        notif.final_message = notif.get_message_for_language(user_lang)

    # Failed SMS notifications
    failed_notifications = (
        Notification.objects
        .filter(sms_status='failed')
        .select_related('user')
        .order_by('-created_at')
    )

    # Precompute language-aware message for failed notifications
    for notif in failed_notifications:
        user_lang = notif.user.language_pref or 'en'
        notif.final_message = notif.get_message_for_language(user_lang)

    # Dropdown data
    equbs = Equb.objects.all().order_by('name_en')
    users = User.objects.all().order_by('full_name')

    # Language distribution stats
    all_users = User.objects.all()
    language_stats = NotificationService.get_user_language_distribution(all_users)
    active_equbs = Equb.objects.filter(status='active')
    # Predefined templates
    templates = NotificationService.get_predefined_templates()

    context = {
        'total_notifications': total_notifications,
        'unread_notifications': unread_notifications,
        'sms_notifications': sms_notifications,
        'failed_sms': failed_sms,
        'active_equbs': active_equbs,
        'recent_notifications': recent_notifications,
        'failed_notifications': failed_notifications,
        'equbs': equbs,
        'users': users,
        'language_stats': language_stats,
        'templates': templates,
        'active_tab': 'notifications',
    }

    return render(request, 'notifications.html', context)

@csrf_exempt
@require_http_methods(["POST"])
def api_send_notification(request):
    """Enhanced API endpoint to send notifications with multi-language support using NotificationService"""
    try:
        data = json.loads(request.body)
        
        # Get recipient information
        recipient_type = data.get('recipient_type', 'all')
        notification_type = data.get('notification_type', 'info')
        channel = data.get('channel', 'app')
        
        # Get multi-language messages
        message_en = data.get('message_en', '').strip()
        message_am = data.get('message_am', '').strip()
        message_or = data.get('message_or', '').strip()
        message_ti = data.get('message_ti', '').strip()
        
        # Validate at least one language message is provided
        if not any([message_en, message_am, message_or, message_ti]):
            return JsonResponse({
                'success': False,
                'message': 'Please provide message in at least one language'
            }, status=400)
        
        # Validate SMS message length if channel includes SMS
        if channel in ['sms', 'both']:
            for msg in [message_en, message_am, message_or, message_ti]:
                if msg and len(msg) > 160:
                    logger.warning(f"SMS message exceeds 160 characters: {len(msg)} chars")
        
        users = []
        related_equb = None
        recipient_details = {}
        
        # Determine recipients based on type
        if recipient_type == 'all':
            users = User.objects.filter(is_verified=True)
            recipient_details = {
                'type': 'all',
                'description': 'All verified users',
                'count': users.count()
            }
            
        elif recipient_type == 'equb':
            equb_id = data.get('equb_id')
            if not equb_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Equb ID is required for equb notifications'
                }, status=400)
            
            related_equb = get_object_or_404(Equb, id=equb_id)
            memberships = related_equb.memberships.filter(status='active').select_related('user')
            users = [membership.user for membership in memberships if membership.user.is_verified]
            
            recipient_details = {
                'type': 'equb',
                'equb_name': related_equb.name_en,
                'equb_round': related_equb.current_round,
                'description': f'Active members of {related_equb.name_en}',
                'count': len(users)
            }
            
        elif recipient_type == 'user':
            user_id = data.get('user_id')
            if not user_id:
                return JsonResponse({
                    'success': False,
                    'message': 'User ID is required for single user notifications'
                }, status=400)
            
            user = get_object_or_404(User, id=user_id)
            users = [user] if user.is_verified else []
            
            recipient_details = {
                'type': 'user',
                'user_name': user.full_name,
                'user_email': user.email,
                'description': f'Single user: {user.full_name}',
                'count': len(users)
            }
            
        elif recipient_type == 'unpaid':
            equb_id = data.get('unpaid_equb_id')
            if not equb_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Equb ID is required for unpaid member notifications'
                }, status=400)
            
            related_equb = get_object_or_404(Equb, id=equb_id)
            current_round = related_equb.current_round
            
            # Get paid members for current round
            paid_memberships = Payment.objects.filter(
                round_number=current_round,
                status='completed',
                membership__equb=related_equb
            ).values_list('membership_id', flat=True)
            
            # Get unpaid active members (not robots, not won yet)
            unpaid_memberships = related_equb.memberships.filter(
                status='active',
                has_won=False,
                is_robot=False
            ).exclude(
                id__in=paid_memberships
            ).select_related('user')
            
            users = [membership.user for membership in unpaid_memberships if membership.user.is_verified]
            
            recipient_details = {
                'type': 'unpaid',
                'equb_name': related_equb.name_en,
                'equb_round': current_round,
                'contribution_amount': float(related_equb.contribution_amount),
                'description': f'Unpaid members of {related_equb.name_en} (Round {current_round})',
                'count': len(users),
                'total_members': related_equb.memberships.filter(status='active').count(),
                'paid_members': len(paid_memberships)
            }
            
        else:
            return JsonResponse({
                'success': False,
                'message': f'Invalid recipient type: {recipient_type}'
            }, status=400)
        
        if not users:
            return JsonResponse({
                'success': False,
                'message': 'No recipients found for the specified criteria'
            }, status=400)
        
        # Send notifications using NotificationService with multi-language support
        sent_count = 0
        failed_count = 0
        language_distribution = {}
        
        for user in users:
            try:
                # Use NotificationService for multi-language notification creation
                notification = NotificationService.create_multi_language_notification(
                    user=user,
                    message_en=message_en,
                    message_am=message_am,
                    message_or=message_or,
                    message_ti=message_ti,
                    notif_type=notification_type,
                    channel=channel,
                    related_equb=related_equb
                )
                
                if notification:
                    sent_count += 1
                    
                    # Track language distribution
                    lang = user.language_pref or 'en'
                    language_distribution[lang] = language_distribution.get(lang, 0) + 1
                    
                    logger.info(f"✅ Notification sent to {user.email} in language {lang}")
                    
                    # If SMS is included and user has phone, log SMS status
                    if channel in ['sms', 'both'] and user.phone_number:
                        logger.info(f"📱 SMS queued for {user.phone_number}")
                else:
                    failed_count += 1
                    logger.error(f"❌ Failed to create notification for {user.email}")
                
            except Exception as e:
                failed_count += 1
                logger.error(f"Error sending notification to {user.email}: {e}")
        
        # Prepare success message based on counts
        if sent_count > 0 and failed_count == 0:
            message = f'✅ Successfully sent {sent_count} notification(s)! All delivered.'
        elif sent_count > 0 and failed_count > 0:
            message = f'⚠️ Sent {sent_count} notification(s), {failed_count} failed.'
        else:
            message = f'❌ Failed to send any notifications.'
        
        # Add channel info to message
        channel_display = {
            'app': 'In-App',
            'sms': 'SMS',
            'both': 'In-App & SMS'
        }.get(channel, channel)
        
        message += f' Channel: {channel_display}'
        
        # Format language distribution for display
        formatted_lang_dist = {}
        lang_names = {
            'en': 'English',
            'am': 'Amharic',
            'or': 'Oromo',
            'ti': 'Tigrigna'
        }
        
        for lang_code, count in language_distribution.items():
            lang_name = lang_names.get(lang_code, lang_code.upper())
            formatted_lang_dist[lang_name] = count
        
        return JsonResponse({
            'success': True,
            'message': message,
            'notification_count': sent_count,  # Changed from sent_count to match JS
            'sent_count': sent_count,
            'failed_count': failed_count,
            'language_distribution': formatted_lang_dist,
            'total_recipients': len(users),
            'recipient_details': recipient_details,
            'channel': channel,
            'notification_type': notification_type
        })
        
    except json.JSONDecodeError:
        logger.error("Invalid JSON in request body")
        return JsonResponse({
            'success': False,
            'message': 'Invalid JSON data in request'
        }, status=400)
        
    except Exception as e:
        logger.error(f"Error in api_send_notification: {e}", exc_info=True)
        return JsonResponse({
            'success': False,
            'message': f'Server error: {str(e)}'
        }, status=500)
@require_http_methods(["GET"])
def api_user_language_stats(request):
    """API endpoint to get user language preference statistics"""
    language_stats = User.objects.values('language_pref').annotate(
        count=Count('id')
    ).order_by('-count')
    
    stats_data = []
    for stat in language_stats:
        language_map = {
            'en': 'English',
            'am': 'Amharic',
            'or': 'Oromo',
            'ti': 'Tigrigna'
        }
        stats_data.append({
            'language': language_map.get(stat['language_pref'], stat['language_pref']),
            'code': stat['language_pref'],
            'count': stat['count']
        })
    
    return JsonResponse({
        'success': True,
        'language_stats': stats_data
    })
@csrf_exempt
@require_http_methods(["POST"])
def api_mark_all_read(request):
    """API endpoint to mark all notifications as read"""
    try:
        # Update all notifications to read
        updated_count = Notification.objects.filter(is_read=False).update(is_read=True)
        
        return JsonResponse({
            'success': True,
            'message': f'Marked {updated_count} notifications as read',
            'updated_count': updated_count
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error marking notifications as read: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_notifications_list(request):
    """API endpoint to get paginated list of notifications"""
    # Get query parameters
    page = int(request.GET.get('page', 1))
    search = request.GET.get('search', '')
    notification_type = request.GET.get('type', '')
    channel = request.GET.get('channel', '')
    read_status = request.GET.get('read_status', '')
    date_range = request.GET.get('date_range', '')
    
    # Base queryset
    notifications = Notification.objects.select_related(
        'user', 'related_equb'
    ).all().order_by('-created_at')
    
    # Apply filters
    if search:
        notifications = notifications.filter(
            Q(user__full_name__icontains=search) |
            Q(message__icontains=search) |
            Q(user__email__icontains=search)
        )
    
    if notification_type:
        notifications = notifications.filter(type=notification_type)
    
    if channel:
        notifications = notifications.filter(channel=channel)
    
    if read_status == 'read':
        notifications = notifications.filter(is_read=True)
    elif read_status == 'unread':
        notifications = notifications.filter(is_read=False)
    
    if date_range:
        if date_range == 'today':
            today = timezone.now().date()
            notifications = notifications.filter(created_at__date=today)
        elif date_range == 'week':
            week_ago = timezone.now() - timedelta(days=7)
            notifications = notifications.filter(created_at__gte=week_ago)
        elif date_range == 'month':
            month_ago = timezone.now() - timedelta(days=30)
            notifications = notifications.filter(created_at__gte=month_ago)
    
    # Pagination
    paginator = Paginator(notifications, 10)
    try:
        notifications_page = paginator.page(page)
    except:
        notifications_page = paginator.page(1)
    
    # Prepare response data
    notifications_data = []
    for notification in notifications_page:
        notifications_data.append({
            'id': notification.id,
            'user': {
                'id': notification.user.id,
                'name': notification.user.full_name,
                'email': notification.user.email
            },
            'message': notification.message,
            'type': notification.type,
            'channel': notification.channel,
            'is_read': notification.is_read,
            'sms_status': notification.sms_status,
            'created_at': notification.created_at.isoformat(),
            'related_equb': {
                'id': notification.related_equb.id,
                'name': notification.related_equb.name_en
            } if notification.related_equb else None
        })
    
    return JsonResponse({
        'notifications': notifications_data,
        'total_pages': paginator.num_pages,
        'current_page': page,
        'total_count': paginator.count
    })

@csrf_exempt
@require_http_methods(["POST"])
def api_retry_sms(request, notification_id):
    """API endpoint to retry failed SMS using NotificationService"""
    try:
        # Use NotificationService to retry SMS
        success = NotificationService.retry_failed_sms(notification_id)
        
        if success:
            return JsonResponse({
                'success': True,
                'message': 'SMS retry initiated successfully'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'Failed to retry SMS - notification not found or not in failed status'
            }, status=400)
        
    except Exception as e:
        logger.error(f"Error retrying SMS for notification {notification_id}: {e}")
        return JsonResponse({
            'success': False,
            'message': f'Error retrying SMS: {str(e)}'
        }, status=400)
    

@require_http_methods(["GET"])
def api_notification_templates(request):
    """API endpoint to get predefined notification templates"""
    templates = NotificationService.get_predefined_templates()
    return JsonResponse({
        'success': True,
        'templates': templates
    })

@require_http_methods(["GET"])
def api_notification_stats(request):
    """API endpoint to get notification statistics for charts"""
    # Notifications by type (last 30 days)
    thirty_days_ago = timezone.now() - timedelta(days=30)
    
    type_stats = Notification.objects.filter(
        created_at__gte=thirty_days_ago
    ).values('type').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Notifications by channel
    channel_stats = Notification.objects.filter(
        created_at__gte=thirty_days_ago
    ).values('channel').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Daily notifications (last 7 days)
    daily_stats = []
    for i in range(7):
        date = timezone.now().date() - timedelta(days=i)
        count = Notification.objects.filter(
            created_at__date=date
        ).count()
        daily_stats.append({
            'date': date.isoformat(),
            'count': count
        })
    
    daily_stats.reverse()
    
    data = {
        'type_stats': list(type_stats),
        'channel_stats': list(channel_stats),
        'daily_stats': daily_stats,
    }
    
    return JsonResponse({
        'success': True,
        'stats': data
    })
# Update the analytics_page function in views.py
@login_required
def analytics_page(request):
    """Analytics dashboard with key metrics and commission tracking"""
    
    # Time ranges
    today = timezone.now().date()
    month_ago = today - timedelta(days=30)
    
    # Basic platform statistics
    total_users = User.objects.count()
    total_equbs = Equb.objects.count()
    
    # Calculate total revenue from completed payments
    total_revenue = Payment.objects.filter(status='completed').aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    # Calculate total commission from processed payouts
    total_commission = Payout.objects.filter(status='processed').aggregate(
        total=Sum('fee_amount')
    )['total'] or 0
    
    # Growth metrics
    new_users_month = User.objects.filter(created_at__date__gte=month_ago).count()
    
    # Active metrics
    active_equbs = Equb.objects.filter(status='active').count()
    active_cycles = Cycle.objects.filter(status='active').count()
    total_draws = Draw.objects.count()
    
    # Revenue metrics
    revenue_month = Payment.objects.filter(
        status='completed', 
        payment_date__date__gte=month_ago
    ).aggregate(total=Sum('amount'))['total'] or 0
    
    # Commission metrics
    commission_month = Payout.objects.filter(
        status='processed',
        processed_date__date__gte=month_ago
    ).aggregate(total=Sum('fee_amount'))['total'] or 0
    
    # Regional distribution
    regional_users = User.objects.exclude(user_region='').values('user_region').annotate(
        count=Count('id')
    ).order_by('-count')[:10]
    
    # Status distribution
    equb_status_stats = Equb.objects.values('status').annotate(
        count=Count('id')
    )
    
    # Top performing equbs
    top_equbs_data = []
    for equb in Equb.objects.all()[:10]:
        # Calculate total payout for this equb
        total_payout = Draw.objects.filter(
            cycle__equb=equb
        ).aggregate(total=Sum('amount'))['total'] or 0
        
        # Count draws for this equb
        draw_count = Draw.objects.filter(cycle__equb=equb).count()
        
        if total_payout > 0:
            top_equbs_data.append({
                'equb': equb,
                'total_payout': total_payout,
                'draw_count': draw_count
            })
    
    # Sort by total payout and take top 5
    top_equbs = sorted(top_equbs_data, key=lambda x: x['total_payout'], reverse=True)[:5]
    
    context = {
        # Basic stats
        'total_users': total_users,
        'total_equbs': total_equbs,
        'total_revenue': total_revenue,
        'total_commission': total_commission,
        'total_draws': total_draws,
        
        # Growth metrics
        'new_users_month': new_users_month,
        
        # Active metrics
        'active_equbs': active_equbs,
        'active_cycles': active_cycles,
        
        # Revenue metrics
        'revenue_month': revenue_month,
        'commission_month': commission_month,
        
        # Distributions
        'regional_users': list(regional_users),
        'equb_status_stats': list(equb_status_stats),
        
        # Performance
        'top_equbs': top_equbs,
        
        'active_tab': 'analytics',
    }
    
    return render(request, 'analytics.html', context)
@login_required
@require_http_methods(["GET"])
def api_analytics_commissions(request):
    """API endpoint for commission data with time filtering"""
    range_param = request.GET.get('range', 'month')
    
    # Define date ranges
    today = timezone.now().date()
    if range_param == 'today':
        start_date = today
    elif range_param == 'week':
        start_date = today - timedelta(days=7)
    elif range_param == 'month':
        start_date = today - timedelta(days=30)
    else:  # all time
        start_date = None
    
    # Base queryset
    payouts = Payout.objects.filter(status='processed')
    
    # Apply date filter if needed
    if start_date:
        payouts = payouts.filter(processed_date__date__gte=start_date)
    
    # Get commission data
    commissions_data = []
    for payout in payouts.select_related(
        'draw__cycle__equb', 
        'recipient__user'
    ).order_by('-processed_date')[:100]:  # Limit to recent 100 for performance
        
        commissions_data.append({
            'date': payout.processed_date.strftime('%Y-%m-%d') if payout.processed_date else payout.created_at.strftime('%Y-%m-%d'),
            'equb_name': payout.draw.cycle.equb.name_en if payout.draw and payout.draw.cycle else 'N/A',
            'equb_type': payout.draw.cycle.equb.equb_type.name_en if payout.draw and payout.draw.cycle and payout.draw.cycle.equb.equb_type else 'General',
            'winner_name': payout.recipient.user.full_name,
            'winner_email': payout.recipient.user.email,
            'gross_amount': float(payout.gross_amount),
            'fee_percentage': float(payout.fee_percentage),
            'fee_amount': float(payout.fee_amount),
            'net_amount': float(payout.net_amount),
        })
    
    # Calculate summary statistics
    total_commission = sum(item['fee_amount'] for item in commissions_data)
    commission_count = len(commissions_data)
    avg_commission = total_commission / commission_count if commission_count > 0 else 0
    
    # Find top equb commission
    equb_commissions = {}
    for item in commissions_data:
        equb_name = item['equb_name']
        if equb_name not in equb_commissions:
            equb_commissions[equb_name] = 0
        equb_commissions[equb_name] += item['fee_amount']
    
    top_equb_commission = max(equb_commissions.values()) if equb_commissions else 0
    
    return JsonResponse({
        'success': True,
        'commissions': commissions_data,
        'total_commission': total_commission,
        'commission_count': commission_count,
        'avg_commission': avg_commission,
        'top_equb_commission': top_equb_commission,
    })

@login_required
def admin_analytics_export(request):
    """Enhanced analytics export with time filtering for commission data"""
    export_type = request.GET.get('type', 'full')
    range_param = request.GET.get('range', 'all')
    
    # Define date ranges
    today = timezone.now().date()
    if range_param == 'today':
        start_date = today
    elif range_param == 'week':
        start_date = today - timedelta(days=7)
    elif range_param == 'month':
        start_date = today - timedelta(days=30)
    else:  # all time
        start_date = None
    
    if export_type == 'commissions':
        return export_commissions_data(start_date, range_param)
    else:
        return export_full_analytics(start_date, range_param)

def export_commissions_data(start_date, range_name):
    """Export commission data to CSV with time filtering"""
    response = HttpResponse(content_type='text/csv')
    filename = f'commissions_export_{range_name}_{timezone.now().strftime("%Y%m%d_%H%M")}.csv'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    
    writer = csv.writer(response)
    
    # Header row
    writer.writerow([
        'Date', 'Equb Name', 'Equb Type', 'Winner Name', 'Winner Email',
        'Gross Amount', 'Fee Percentage', 'Commission', 'Net Amount', 'Status'
    ])
    
    # Get commission data
    payouts = Payout.objects.filter(status='processed')
    if start_date:
        payouts = payouts.filter(processed_date__date__gte=start_date)
    
    for payout in payouts.select_related(
        'draw__cycle__equb', 
        'recipient__user',
        'draw__cycle__equb__equb_type'
    ):
        equb_name = payout.draw.cycle.equb.name_en if payout.draw and payout.draw.cycle else 'N/A'
        equb_type = payout.draw.cycle.equb.equb_type.name_en if payout.draw and payout.draw.cycle and payout.draw.cycle.equb.equb_type else 'General'
        winner_name = payout.recipient.user.full_name
        winner_email = payout.recipient.user.email
        date = payout.processed_date if payout.processed_date else payout.created_at
        
        writer.writerow([
            date.strftime('%Y-%m-%d'),
            equb_name,
            equb_type,
            winner_name,
            winner_email,
            float(payout.gross_amount),
            float(payout.fee_percentage),
            float(payout.fee_amount),
            float(payout.net_amount),
            payout.status
        ])
    
    return response

def export_full_analytics(start_date, range_name):
    """Export comprehensive analytics data"""
    response = HttpResponse(content_type='text/csv')
    filename = f'analytics_export_{range_name}_{timezone.now().strftime("%Y%m%d_%H%M")}.csv'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    
    writer = csv.writer(response)
    
    # Header for full analytics
    writer.writerow(['Metric Category', 'Metric', 'Value', 'Time Range'])
    
    # Basic stats
    writer.writerow(['Users', 'Total Users', User.objects.count(), range_name])
    writer.writerow(['Users', 'New Users This Period', 
                    User.objects.filter(created_at__date__gte=start_date).count() if start_date else User.objects.count(), 
                    range_name])
    
    # Equb stats
    equbs = Equb.objects.all()
    if start_date:
        equbs = equbs.filter(created_at__date__gte=start_date)
    
    writer.writerow(['Equbs', 'Total Equbs', equbs.count(), range_name])
    writer.writerow(['Equbs', 'Active Equbs', equbs.filter(status='active').count(), range_name])
    writer.writerow(['Equbs', 'Forming Equbs', equbs.filter(status='forming').count(), range_name])
    writer.writerow(['Equbs', 'Completed Equbs', equbs.filter(status='completed').count(), range_name])
    
    # Financial stats
    payments = Payment.objects.filter(status='completed')
    if start_date:
        payments = payments.filter(payment_date__date__gte=start_date)
    
    total_revenue = payments.aggregate(total=Sum('amount'))['total'] or 0
    writer.writerow(['Financial', 'Total Revenue', float(total_revenue), range_name])
    
    # Commission stats
    payouts = Payout.objects.filter(status='processed')
    if start_date:
        payouts = payouts.filter(processed_date__date__gte=start_date)
    
    commission_data = payouts.aggregate(
        total_commission=Sum('fee_amount'),
        count=Count('id')
    )
    writer.writerow(['Financial', 'Total Commission', float(commission_data['total_commission'] or 0), range_name])
    writer.writerow(['Financial', 'Commission Transactions', commission_data['count'], range_name])
    
    # Regional distribution
    users = User.objects.all()
    if start_date:
        users = users.filter(created_at__date__gte=start_date)
    
    regional_stats = users.exclude(user_region='').values('user_region').annotate(
        count=Count('id')
    ).order_by('-count')[:10]
    
    writer.writerow(['Regional', 'Top Regions', 'Count', range_name])
    for region in regional_stats:
        writer.writerow(['Regional', region['user_region'] or 'Unknown', region['count'], range_name])
    
    return response




@login_required
def payments_page(request):
    """Main payments management page"""
    # Get query parameters
    page_number = request.GET.get('page', 1)
    status_filter = request.GET.get('status', '')
    search_query = request.GET.get('search', '')
    
    # Base queryset
    payments = Payment.objects.select_related(
        'membership__user', 
        'membership__equb'
    ).all().order_by('-payment_date')
    
    # Apply filters
    if status_filter:
        payments = payments.filter(status=status_filter)
    
    if search_query:
        payments = payments.filter(
            Q(membership__user__full_name__icontains=search_query) |
            Q(membership__user__phone_number__icontains=search_query) |
            Q(membership__equb__name_en__icontains=search_query) |
            Q(reference_id__icontains=search_query)  # Search by reference_id
        )
    
    # Pagination
    paginator = Paginator(payments, 25)
    page_obj = paginator.get_page(page_number)
    
    # Statistics
    total_payments = Payment.objects.count()
    completed_payments = Payment.objects.filter(status='completed').count()
    pending_payments = Payment.objects.filter(status='pending').count()
    failed_payments = Payment.objects.filter(status='failed').count()
    
    # Today's payments
    today = timezone.now().date()
    today_payments = Payment.objects.filter(payment_date__date=today).count()
    
    # Revenue calculations
    total_revenue = Payment.objects.filter(status='completed').aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    revenue_today = Payment.objects.filter(
        status='completed',
        payment_date__date=today
    ).aggregate(total=Sum('amount'))['total'] or 0
    
    # Calculate completion percentage
    completed_percentage = round((completed_payments / total_payments * 100), 1) if total_payments > 0 else 0
    
    context = {
        'payments': page_obj,
        'total_payments': total_payments,
        'completed_payments': completed_payments,
        'pending_payments': pending_payments,
        'failed_payments': failed_payments,
        'today_payments': today_payments,
        'total_revenue': total_revenue,
        'revenue_today': revenue_today,
        'completed_percentage': completed_percentage,
        'active_tab': 'payments',
    }
    
    return render(request, 'payments.html', context)

@require_http_methods(["GET"])
def api_payments_list(request):
    """API endpoint to get paginated and filtered list of payments"""
    # Get query parameters
    page = int(request.GET.get('page', 1))
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    date_range = request.GET.get('date_range', '')
    
    # Base queryset
    payments = Payment.objects.select_related(
        'membership__user', 
        'membership__equb'
    ).all().order_by('-payment_date')
    
    # Apply filters
    if search:
        payments = payments.filter(
            Q(membership__user__full_name__icontains=search) |
            Q(membership__user__phone_number__icontains=search) |
            Q(membership__equb__name_en__icontains=search) |
            Q(reference_id__icontains=search)  # Search by reference_id
        )
    
    if status:
        payments = payments.filter(status=status)
    
    if date_range:
        if date_range == 'today':
            today = timezone.now().date()
            payments = payments.filter(payment_date__date=today)
        elif date_range == 'week':
            week_ago = timezone.now() - timedelta(days=7)
            payments = payments.filter(payment_date__gte=week_ago)
        elif date_range == 'month':
            month_ago = timezone.now() - timedelta(days=30)
            payments = payments.filter(payment_date__gte=month_ago)
    
    # Pagination
    paginator = Paginator(payments, 10)
    try:
        payments_page = paginator.page(page)
    except:
        payments_page = paginator.page(1)
    
    # Prepare response data
    payments_data = []
    for payment in payments_page:
        payments_data.append({
            'id': payment.id,
            'user': {
                'id': payment.membership.user.id,
                'name': payment.membership.user.full_name,
                'email': payment.membership.user.email
            },
            'equb': {
                'id': payment.membership.equb.id,
                'name': payment.membership.equb.name_en
            },
            'round_number': payment.round_number,
            'amount': str(payment.amount),
            'status': payment.status,
            'payment_date': payment.payment_date.isoformat(),
            'due_date': payment.due_date.isoformat(),
            'reference_id': payment.reference_id,  # Include reference_id
            'created_at': payment.created_at.isoformat(),
            'payment_method':payment.payment_method,
        
        })
    
    return JsonResponse({
        'payments': payments_data,
        'total_pages': paginator.num_pages,
        'current_page': page,
        'total_count': paginator.count
    })

@require_http_methods(["GET"])
def api_payment_detail(request, payment_id):
    """API endpoint to get detailed payment information"""
    try:
        payment = get_object_or_404(
            Payment.objects.select_related(
                'membership__user',
                'membership__equb'
            ),
            id=payment_id
        )
        
        payment_data = {
            'id': payment.id,
            'user_name': payment.membership.user.full_name,
            'user_email': payment.membership.user.email,
            'equb_name': payment.membership.equb.name_en,
            'round_number': payment.round_number,
            'amount': str(payment.amount),
            'status': payment.status,
            'payment_date': payment.payment_date.isoformat(),
            'due_date': payment.due_date.isoformat(),
            'reference_id': payment.reference_id,  # Include reference_id
            'created_at': payment.created_at.isoformat()
        }
        
        return JsonResponse({
            'success': True,
            'payment': payment_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching payment details: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_payment_complete(request, payment_id):
    """API endpoint to mark a payment as completed"""
    try:
        payment = get_object_or_404(Payment, id=payment_id)
        
        if payment.status == 'pending':
            payment.status = 'completed'
            payment.save()
            
            return JsonResponse({
                'success': True,
                'message': 'Payment marked as completed successfully!'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': f'Payment is already {payment.status}'
            }, status=400)
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating payment: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_payments_export(request):
    """API endpoint to export payments data"""
    import csv
    from django.http import HttpResponse
    
    # Get filters from request
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    date_range = request.GET.get('date_range', '')
    
    payments = Payment.objects.select_related(
        'membership__user', 
        'membership__equb'
    ).all().order_by('-payment_date')
    
    # Apply filters
    if search:
        payments = payments.filter(
            Q(membership__user__full_name__icontains=search) |
            Q(membership__user__email__icontains=search) |
            Q(membership__equb__name_en__icontains=search)
        )
    
    if status:
        payments = payments.filter(status=status)
    
    if date_range == 'today':
        today = timezone.now().date()
        payments = payments.filter(payment_date__date=today)
    elif date_range == 'week':
        week_ago = timezone.now() - timedelta(days=7)
        payments = payments.filter(payment_date__gte=week_ago)
    elif date_range == 'month':
        month_ago = timezone.now() - timedelta(days=30)
        payments = payments.filter(payment_date__gte=month_ago)
    
    # Create CSV response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="payments_export.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'Payment ID', 'User Name', 'User Email', 'Equb Name', 
        'Round Number', 'Amount', 'Status', 'Payment Date', 
        'Due Date', 'Reference ID'
    ])
    
    for payment in payments:
        writer.writerow([
            payment.id,
            payment.membership.user.full_name,
            payment.membership.user.email,
            payment.membership.equb.name_en,
            payment.round_number,
            float(payment.amount),
            payment.status,
            payment.payment_date.strftime('%Y-%m-%d %H:%M'),
            payment.due_date.strftime('%Y-%m-%d %H:%M'),
            payment.reference_id or ''
        ])
    
    return response

@require_http_methods(["GET"])
def api_payments_stats(request):
    """API endpoint to get payment statistics for charts"""
    # Payment status distribution
    status_stats = Payment.objects.values('status').annotate(
        count=Count('id'),
        total_amount=Sum('amount')
    ).order_by('-count')
    
    # Daily revenue (last 7 days)
    daily_revenue = []
    for i in range(6, -1, -1):
        date = timezone.now().date() - timedelta(days=i)
        day_revenue = Payment.objects.filter(
            status='completed',
            payment_date__date=date
        ).aggregate(total=Sum('amount'))['total'] or 0
        
        daily_revenue.append({
            'date': date.isoformat(),
            'revenue': float(day_revenue)
        })
    
    data = {
        'status_stats': list(status_stats),
        'daily_revenue': daily_revenue,
    }
    
    return JsonResponse({
        'success': True,
        'stats': data
    })

# Add these imports at the top if not already present
from django.core.paginator import Paginator
from django.utils import timezone
from datetime import timedelta
from .models import Payout, Draw, Membership, User, Equb, Transaction
from django.db.models import Q, Count, Sum
import json

@login_required
def payouts_page(request):
    """Main payouts management page"""
    # Get query parameters
    page_number = request.GET.get('page', 1)
    status_filter = request.GET.get('status', '')
    search_query = request.GET.get('search', '')
    
    # Base queryset for payouts
    payouts = Payout.objects.select_related(
        'draw__cycle__equb',
        'draw__winner_user',
        'recipient__user'
    ).all().order_by('-created_at')
    
    # Apply filters
    if status_filter:
        payouts = payouts.filter(status=status_filter)
    
    if search_query:
        payouts = payouts.filter(
            Q(recipient__user__full_name__icontains=search_query) |
            Q(recipient__user__email__icontains=search_query) |
            Q(draw__cycle__equb__name_en__icontains=search_query)
        )
    
    # Pagination
    paginator = Paginator(payouts, 25)
    page_obj = paginator.get_page(page_number)
    
    # Get available winners (draws without payouts)
    paid_out_draw_ids = Payout.objects.values_list('draw_id', flat=True)
    available_winners = Draw.objects.exclude(
        id__in=paid_out_draw_ids
    ).select_related(
        'winner_user', 'equb', 'cycle__equb'
    ).order_by('-draw_date')[:20] 
    
    # Statisticsf
    total_payouts = Payout.objects.count()
    processed_payouts = Payout.objects.filter(status='processed').count()
    pending_payouts = Payout.objects.filter(status='pending').count()
    failed_payouts = Payout.objects.filter(status='failed').count()
    
    # Today's payouts
    today = timezone.now().date()
    today_payouts = Payout.objects.filter(created_at__date=today).count()
    
    # Amount calculations
    total_amount = Payout.objects.filter(status='processed').aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    amount_today = Payout.objects.filter(
        status='processed',
        processed_date__date=today
    ).aggregate(total=Sum('amount'))['total'] or 0
    
    pending_amount = Payout.objects.filter(status='pending').aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    # Calculate processed percentage
    processed_percentage = round((processed_payouts / total_payouts * 100), 1) if total_payouts > 0 else 0
    
    context = {
        'payouts': page_obj,
        'available_winners': available_winners,
        'total_payouts': total_payouts,
        'processed_payouts': processed_payouts,
        'pending_payouts': pending_payouts,
        'failed_payouts': failed_payouts,
        'today_payouts': today_payouts,
        'total_amount': total_amount,
        'amount_today': amount_today,
        'pending_amount': pending_amount,
        'processed_percentage': processed_percentage,
        'active_tab': 'payouts',
    }
    
    return render(request, 'payouts.html', context)

@require_http_methods(["GET"])
def api_payouts_list(request):
    """API endpoint to get paginated and filtered list of payouts"""
    # Get query parameters
    page = int(request.GET.get('page', 1))
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    date_range = request.GET.get('date_range', '')
    
    # Base queryset
    payouts = Payout.objects.select_related(
        'draw__cycle__equb',
        'draw__winner_user',
        'recipient__user'
    ).all().order_by('-created_at')
    
    # Apply filters
    if search:
        payouts = payouts.filter(
            Q(recipient__user__full_name__icontains=search) |
            Q(recipient__user__email__icontains=search) |
            Q(draw__cycle__equb__name_en__icontains=search)
        )
    
    if status:
        payouts = payouts.filter(status=status)
    
    if date_range:
        if date_range == 'today':
            today = timezone.now().date()
            payouts = payouts.filter(created_at__date=today)
        elif date_range == 'week':
            week_ago = timezone.now() - timedelta(days=7)
            payouts = payouts.filter(created_at__gte=week_ago)
        elif date_range == 'month':
            month_ago = timezone.now() - timedelta(days=30)
            payouts = payouts.filter(created_at__gte=month_ago)
    
    # Pagination
    paginator = Paginator(payouts, 10)
    try:
        payouts_page = paginator.page(page)
    except:
        payouts_page = paginator.page(1)
    
    # Prepare response data
    payouts_data = []
    for payout in payouts_page:
        payouts_data.append({
            'id': str(payout.id),
            'winner': {
                'id': payout.recipient.user.id,
                'name': payout.recipient.user.full_name,
                'email': payout.recipient.user.email
            },
            'equb': {
                'id': payout.draw.cycle.equb.id,
                'name': payout.draw.cycle.equb.name_en
            },
            'round_number': payout.draw.cycle.round_number,
            'amount': str(payout.amount),
            'status': payout.status,
            'created_at': payout.created_at.isoformat(),
            'processed_date': payout.processed_date.isoformat() if payout.processed_date else None,
            'collateral': payout.collateral.url if payout.collateral else None
        })
    
    return JsonResponse({
        'payouts': payouts_data,
        'total_pages': paginator.num_pages,
        'current_page': page,
        'total_count': paginator.count
    })

@require_http_methods(["GET"])
def api_payout_detail(request, payout_id):
    """API endpoint to get detailed payout information"""
    try:
        payout = get_object_or_404(
            Payout.objects.select_related(
                'draw__cycle__equb',
                'draw__winner_user',
                'recipient__user'
            ),
            id=payout_id
        )
        
        payout_data = {
            'id': str(payout.id),
            'winner_name': payout.recipient.user.full_name,
            'winner_email': payout.recipient.user.email,
            'equb_name': payout.draw.cycle.equb.name_en,
            'round_number': payout.draw.cycle.round_number,
            'amount': str(payout.amount),
            'status': payout.status,
            'created_at': payout.created_at.isoformat(),
            'processed_date': payout.processed_date.isoformat() if payout.processed_date else None,
            'collateral': payout.collateral.url if payout.collateral else None
        }
        
        return JsonResponse({
            'success': True,
            'payout': payout_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching payout details: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_payout_create(request):
    """API endpoint to create a new manual payout with fee calculation"""
    try:
        draw_id = request.POST.get('draw_id')
        amount = request.POST.get('amount')
        collateral = request.FILES.get('collateral')
        
        print(f"Creating payout - Draw ID: {draw_id}, Amount: {amount}")

        if not draw_id or not amount:
            return JsonResponse({
                'success': False,
                'message': 'Draw ID and amount are required'
            }, status=400)
        
        # Get the draw with proper related fields
        draw = get_object_or_404(
            Draw.objects.select_related('winner_user', 'equb', 'cycle__equb'),
            id=draw_id
        )
        
        # Check if payout already exists for this draw
        if Payout.objects.filter(draw=draw).exists():
            return JsonResponse({
                'success': False,
                'message': 'Payout already exists for this draw'
            }, status=400)
        
        # Get the equb (use direct relation or through cycle)
        equb = draw.equb if draw.equb else draw.cycle.equb
        
        # Get the membership for the winner
        membership = get_object_or_404(
            Membership, 
            user=draw.winner_user, 
            equb=equb
        )
        
        # Validate amount
        try:
            gross_amount = Decimal(amount)
            if gross_amount <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Amount must be positive'
                }, status=400)
        except (ValueError):
            return JsonResponse({
                'success': False,
                'message': 'Invalid amount format'
            }, status=400)
        
        # Calculate fees based on equb's fee percentage
        # Ensure fee_percentage is a Decimal to avoid mixing Decimal and float
        try:
            fee_percentage = Decimal(str(equb.fee_percentage)) if equb.fee_percentage is not None else Decimal('0.0')
        except Exception:
            fee_percentage = Decimal('0.0')
        fee_amount = (gross_amount * fee_percentage) / Decimal('100.0')
        net_amount = gross_amount - fee_amount
        
        # Create payout with fee calculation
        payout = Payout(
            draw=draw,
            recipient=membership,
            gross_amount=gross_amount,
            fee_percentage=fee_percentage,
            fee_amount=fee_amount,
            net_amount=net_amount,
            amount=net_amount,  # This is the actual amount to be paid out
            status='pending'
        )
        
        if collateral:
            # Validate file type and size
            if collateral.size > 10 * 1024 * 1024:  # 10MB limit
                return JsonResponse({
                    'success': False,
                    'message': 'File size must be less than 10MB'
                }, status=400)
            
            allowed_types = ['application/pdf', 'image/jpeg', 'image/jpg', 'image/png']
            if collateral.content_type not in allowed_types:
                return JsonResponse({
                    'success': False,
                    'message': 'Invalid file type. Only PDF, JPEG, JPG, and PNG are allowed.'
                }, status=400)
            
            payout.collateral = collateral
        
        payout.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Payout created successfully!',
            'payout_id': str(payout.id),
            'fee_breakdown': {
                'gross_amount': float(gross_amount),
                'fee_percentage': float(fee_percentage),
                'fee_amount': float(fee_amount),
                'net_amount': float(net_amount)
            }
        })
        
    except Exception as e:
        print(f"Error creating payout: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error creating payout: {str(e)}'
        }, status=400)
# Add to views.py - Category Edit/Update Views
@csrf_exempt
@require_http_methods(["POST"])
def api_category_edit(request, category_id):
    """
    API endpoint to edit an existing category
    """
    try:
        category = get_object_or_404(Category, id=category_id)
        data = json.loads(request.body)
        
        # Update fields
        updatable_fields = ['name_en', 'name_am', 'name_or', 'name_ti', 'icon']
        
        for field in updatable_fields:
            if field in data:
                setattr(category, field, data[field])
        
        category.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Category updated successfully!'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating category: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_category_detail(request, category_id):
    """
    API endpoint to get detailed category information
    """
    try:
        category = get_object_or_404(Category, id=category_id)
        
        category_data = {
            'id': category.id,
            'name_en': category.name_en,
            'name_am': category.name_am,
            'name_or': category.name_or,
            'name_ti': category.name_ti,
            'icon': category.icon,
            'created_at': category.created_at.isoformat() if category.created_at else None,
        }
        
        return JsonResponse({
            'success': True,
            'category': category_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching category details: {str(e)}'
        }, status=400)

# Add to views.py - Organization Edit/Update Views
@csrf_exempt
@require_http_methods(["POST"])
def api_organization_edit(request, organization_id):
    """
    API endpoint to edit an existing organization
    """
    try:
        organization = get_object_or_404(Organization, id=organization_id)
        
        # Handle multipart form data for logo
        if request.content_type == 'multipart/form-data':
            name = request.POST.get('name')
            description = request.POST.get('description', '')
            is_active = request.POST.get('is_active', 'true').lower() == 'true'
            logo = request.FILES.get('logo')
            
            if name:
                organization.name = name
            organization.description = description
            organization.is_active = is_active
            
            if logo:
                # Validate logo file type
                allowed_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif']
                if logo.content_type not in allowed_types:
                    return JsonResponse({
                        'success': False,
                        'message': 'Invalid image format. Please upload JPEG, PNG, or GIF.'
                    }, status=400)
                
                # Validate file size (5MB)
                if logo.size > 5 * 1024 * 1024:
                    return JsonResponse({
                        'success': False,
                        'message': 'Image size must be less than 5MB'
                    }, status=400)
                
                organization.logo = logo
        else:
            # Handle JSON data (without logo)
            data = json.loads(request.body)
            updatable_fields = ['name', 'description', 'is_active']
            
            for field in updatable_fields:
                if field in data:
                    setattr(organization, field, data[field])
        
        organization.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Organization updated successfully!'
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error updating organization: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_organization_detail(request, organization_id):
    """
    API endpoint to get detailed organization information
    """
    try:
        organization = get_object_or_404(Organization, id=organization_id)
        
        organization_data = {
            'id': organization.id,
            'name': organization.name,
            'description': organization.description,
            'code': organization.code,
            'logo': organization.logo.url if organization.logo else None,
            'is_active': organization.is_active,
            'created_at': organization.created_at.isoformat() if organization.created_at else None,
            'active_equbs_count': organization.equbs.filter(status='active').count()
        }
        
        return JsonResponse({
            'success': True,
            'organization': organization_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching organization details: {str(e)}'
        }, status=400)
@require_http_methods(["GET"])
def api_equb_detail_for_fee(request, equb_id):
    """
    API endpoint to get equb details specifically for fee calculation
    """
    try:
        equb = get_object_or_404(Equb, id=equb_id)
        
        equb_data = {
            'id': equb.id,
            'name_en': equb.name_en,
            'fee_percentage': float(equb.fee_percentage) if equb.fee_percentage else 0.0
        }
        
        return JsonResponse({
            'success': True,
            'equb': equb_data
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error fetching equb details: {str(e)}'
        }, status=400)
    


@csrf_exempt
@require_http_methods(["POST"])
def api_bulk_payout_process(request):
    """API endpoint for bulk processing payouts"""
    try:
        data = json.loads(request.body)
        payout_ids = data.get('payout_ids', [])
        
        if not payout_ids:
            return JsonResponse({
                'success': False,
                'message': 'No payout IDs provided'
            }, status=400)
        
        processed_count = 0
        failed_count = 0
        failed_details = []
        total_amount = 0
        
        with transaction.atomic():
            for payout_id in payout_ids:
                try:
                    # Get the payout
                    payout = Payout.objects.get(id=payout_id, status='pending')
                    
                    # Create transaction record
                    transaction_record = Transaction.objects.create(
                        user=payout.recipient.user,
                        amount=payout.net_amount,
                        type='payout',
                        status='completed',
                        description=f'Payout for {payout.draw.cycle.equb.name_en} - Round {payout.draw.cycle.round_number}',
                        draw=payout.draw,
                        cycle=payout.draw.cycle
                    )
                    
                    # Update payout
                    payout.status = 'processed'
                    payout.processed_date = timezone.now()
                    payout.transaction = transaction_record
                    payout.save()
                    
                    processed_count += 1
                    total_amount += payout.net_amount
                    
                except Payout.DoesNotExist:
                    failed_count += 1
                    failed_details.append({
                        'id': payout_id,
                        'reason': 'Payout not found or not pending'
                    })
                except Exception as e:
                    failed_count += 1
                    failed_details.append({
                        'id': payout_id,
                        'reason': str(e)
                    })
        
        return JsonResponse({
            'success': True,
            'message': f'Bulk processing completed: {processed_count} successful, {failed_count} failed',
            'processed_count': processed_count,
            'failed_count': failed_count,
            'total_amount': total_amount,
            'failed_details': failed_details
        }, status=200)
        
    except json.JSONDecodeError as e:
        return JsonResponse({
            'success': False,
            'message': 'Invalid JSON data'
        }, status=400)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JsonResponse({
            'success': False,
            'message': f'Error in bulk processing: {str(e)}'
        }, status=500)

@csrf_exempt
@require_http_methods(["POST"])
def api_bulk_payout_cancel(request):
    """API endpoint for bulk cancelling payouts"""
    try:
        data = json.loads(request.body)
        payout_ids = data.get('payout_ids', [])
        
        if not payout_ids:
            return JsonResponse({
                'success': False,
                'message': 'No payout IDs provided'
            }, status=400)
        
        processed_count = 0
        failed_count = 0
        failed_details = []
        
        for payout_id in payout_ids:
            try:
                payout = Payout.objects.get(id=payout_id, status='pending')
                payout.status = 'cancelled'
                payout.save()
                processed_count += 1
                
            except Payout.DoesNotExist:
                failed_count += 1
                failed_details.append({
                    'id': payout_id,
                    'reason': 'Payout not found or not pending'
                })
            except Exception as e:
                failed_count += 1
                failed_details.append({
                    'id': payout_id,
                    'reason': str(e)
                })
        
        return JsonResponse({
            'success': True,
            'message': f'Bulk cancellation completed: {processed_count} successful, {failed_count} failed',
            'processed_count': processed_count,
            'failed_count': failed_count,
            'failed_details': failed_details
        }, status=200)
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Invalid JSON data'
        }, status=400)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JsonResponse({
            'success': False,
            'message': f'Error in bulk cancellation: {str(e)}'
        }, status=500)
@csrf_exempt
@require_http_methods(["POST"])
def api_payout_process(request, payout_id):
    """API endpoint to process a payout"""
    try:
        payout = get_object_or_404(Payout, id=payout_id)
        
        if payout.status == 'pending':
            # Create transaction record
            transaction = Transaction(
                user=payout.recipient.user,
                amount=payout.amount,
                type='payout',
                status='completed',
                description=f'Payout for {payout.draw.cycle.equb.name_en} - Round {payout.draw.cycle.round_number}',
                draw=payout.draw,
                cycle=payout.draw.cycle
            )
            transaction.save()
            
            # Update payout
            payout.status = 'processed'
            payout.processed_date = timezone.now()
            payout.transaction = transaction
            payout.save()
            
            return JsonResponse({
                'success': True,
                'message': 'Payout processed successfully!'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': f'Payout is already {payout.status}'
            }, status=400)
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error processing payout: {str(e)}'
        }, status=400)

@csrf_exempt
@require_http_methods(["POST"])
def api_payout_cancel(request, payout_id):
    """API endpoint to cancel a payout"""
    try:
        payout = get_object_or_404(Payout, id=payout_id)
        
        if payout.status == 'pending':
            payout.status = 'cancelled'
            payout.save()
            
            return JsonResponse({
                'success': True,
                'message': 'Payout cancelled successfully!'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': f'Cannot cancel payout with status: {payout.status}'
            }, status=400)
            
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Error cancelling payout: {str(e)}'
        }, status=400)

@require_http_methods(["GET"])
def api_payouts_export(request):
    """API endpoint to export payouts data"""
    import csv
    from django.http import HttpResponse
    
    # Get filters from request
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    date_range = request.GET.get('date_range', '')
    
    payouts = Payout.objects.select_related(
        'draw__cycle__equb',
        'recipient__user'
    ).all().order_by('-created_at')
    
    # Apply filters
    if search:
        payouts = payouts.filter(
            Q(recipient__user__full_name__icontains=search) |
            Q(recipient__user__email__icontains=search) |
            Q(draw__cycle__equb__name_en__icontains=search)
        )
    
    if status:
        payouts = payouts.filter(status=status)
    
    if date_range == 'today':
        today = timezone.now().date()
        payouts = payouts.filter(created_at__date=today)
    elif date_range == 'week':
        week_ago = timezone.now() - timedelta(days=7)
        payouts = payouts.filter(created_at__gte=week_ago)
    elif date_range == 'month':
        month_ago = timezone.now() - timedelta(days=30)
        payouts = payouts.filter(created_at__gte=month_ago)
    
    # Create CSV response
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="payouts_export.csv"'
    
    writer = csv.writer(response)
    writer.writerow([
        'Payout ID', 'Winner Name', 'Winner Email', 'Equb Name', 
        'Round Number', 'Amount', 'Status', 'Created Date', 
        'Processed Date'
    ])
    
    for payout in payouts:
        writer.writerow([
            payout.id,
            payout.recipient.user.full_name,
            payout.recipient.user.email,
            payout.draw.cycle.equb.name_en,
            payout.draw.cycle.round_number,
            float(payout.amount),
            payout.status,
            payout.created_at.strftime('%Y-%m-%d %H:%M'),
            payout.processed_date.strftime('%Y-%m-%d %H:%M') if payout.processed_date else ''
        ])
    
    return response

@require_http_methods(["GET"])
def api_available_winners(request):
    """API endpoint to get available winners without payouts"""
    paid_out_draw_ids = Payout.objects.values_list('draw_id', flat=True)
    available_winners = Draw.objects.exclude(
        id__in=paid_out_draw_ids
    ).select_related(
        'winner_user', 'equb'
    ).order_by('-draw_date')
    
    winners_data = []
    for draw in available_winners:
        winners_data.append({
            'id': draw.id,
            'winner': {
                'id': draw.winner_user.id,
                'name': draw.winner_user.full_name,
                'email': draw.winner_user.email
            },
            'equb': {
                'id': draw.equb.id,
                'name': draw.equb.name_en
            },
            'round_number': draw.round_number or draw.cycle.round_number,
            'amount': str(draw.amount),
            'draw_date': draw.draw_date.isoformat()
        })
    
    return JsonResponse({
        'success': True,
        'winners': winners_data
    })
import json
from django.http import JsonResponse
from django.db.models import Q
from .models import Cycle, PreselectedDailyWinner, Equb, Membership

def api_active_cycles_with_preselected(request):
    """Get active cycles with preselected winners"""
    try:
        # Get active cycles that have preselected winners
        cycles = Cycle.objects.filter(
            status='active'
        ).prefetch_related('preselected_daily_winners', 'preselected_daily_winners__membership', 'preselected_daily_winners__membership__user')
        
        cycles_data = []
        for cycle in cycles:
            cycle_data = {
                'id': str(cycle.id),
                'equb_name': cycle.equb.name_en,
                'round_number': cycle.round_number,
                'frequency': cycle.equb.frequency,
                'status': cycle.status,
                'start_date': cycle.start_date.isoformat(),
                'preselected_winners': []
            }
            
            # For daily equbs, get all preselected daily winners
            if cycle.equb.frequency == 'daily':
                daily_winners = cycle.preselected_daily_winners.select_related(
                    'membership', 'membership__user'
                ).order_by('order')
                
                for winner in daily_winners:
                    cycle_data['preselected_winners'].append({
                        'member_id': str(winner.membership.id),
                        'member_name': winner.membership.user.full_name,
                        'member_email': winner.membership.user.email,
                        'order': winner.order
                    })
            # For weekly/monthly, get single preselected winner
            elif cycle.preselected_winner:
                cycle_data['preselected_winners'].append({
                    'member_id': str(cycle.preselected_winner.id),
                    'member_name': cycle.preselected_winner.user.full_name,
                    'member_email': cycle.preselected_winner.user.email,
                    'order': None
                })
            
            # Only include cycles that have preselected winners
            if cycle_data['preselected_winners']:
                cycles_data.append(cycle_data)
        
        return JsonResponse({
            'success': True,
            'cycles': cycles_data
        })
        
    except Exception as e:
        logger.error(f"Error fetching active cycles with preselected winners: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': 'Error fetching active cycles'
        })

def api_preselected_daily_winners(request):
    """Get list of all preselected daily winners with filters"""
    try:
        winners = PreselectedDailyWinner.objects.select_related(
            'cycle', 'cycle__equb', 'membership', 'membership__user'
        ).order_by('-created_at')
        
        # Apply filters
        search = request.GET.get('search', '')
        status_filter = request.GET.get('status', '')
        equb_filter = request.GET.get('equb', '')
        
        if search:
            winners = winners.filter(
                Q(membership__user__full_name__icontains=search) |
                Q(membership__user__email__icontains=search)
            )
        
        if status_filter:
            winners = winners.filter(cycle__status=status_filter)
        
        if equb_filter:
            winners = winners.filter(cycle__equb_id=equb_filter)
        
        winners_data = []
        for winner in winners:
            winners_data.append({
                'id': str(winner.id),
                'cycle_id': str(winner.cycle.id),
                'member_id': str(winner.membership.id),
                'member_name': winner.membership.user.full_name,
                'member_email': winner.membership.user.email,
                'equb_name': winner.cycle.equb.name_en,
                'round_number': winner.cycle.round_number,
                'cycle_status': winner.cycle.status,
                'order': winner.order,
                'created_at': winner.created_at.isoformat()
            })
        
        return JsonResponse({
            'success': True,
            'winners': winners_data
        })
        
    except Exception as e:
        logger.error(f"Error fetching preselected daily winners: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': 'Error fetching preselected winners'
        })

def api_remove_preselected_winner(request, cycle_id):
    """Remove a preselected winner from a cycle"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Method not allowed'})
    
    try:
        data = json.loads(request.body)
        member_id = data.get('member_id')
        order = data.get('order')
        
        cycle = Cycle.objects.get(id=cycle_id)
        
        # For daily equbs with order
        if order and cycle.equb.frequency == 'daily':
            winner = PreselectedDailyWinner.objects.get(
                cycle=cycle,
                membership_id=member_id,
                order=order
            )
            winner.delete()
        # For single preselected winner (weekly/monthly)
        elif cycle.preselected_winner and str(cycle.preselected_winner.id) == member_id:
            cycle.preselected_winner = None
            cycle.save()
        else:
            return JsonResponse({
                'success': False,
                'message': 'Winner not found'
            })
        
        return JsonResponse({
            'success': True,
            'message': 'Preselected winner removed successfully'
        })
        
    except PreselectedDailyWinner.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Preselected winner not found'
        })
    except Cycle.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Cycle not found'
        })
    except Exception as e:
        logger.error(f"Error removing preselected winner: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': 'Error removing preselected winner'
        })

def api_conduct_cycle_draw(request, cycle_id):
    """Manually conduct draw for a specific cycle"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Method not allowed'})
    
    try:
        cycle = Cycle.objects.get(id=cycle_id)
        
        if cycle.status != 'active':
            return JsonResponse({
                'success': False,
                'message': 'Cannot conduct draw for inactive cycle'
            })
        
        # Use the existing conduct_draw method
        result = cycle.conduct_draw()
        
        if result:
            return JsonResponse({
                'success': True,
                'message': 'Draw conducted successfully'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'Failed to conduct draw'
            })
            
    except Cycle.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Cycle not found'
        })
    except Exception as e:
        logger.error(f"Error conducting cycle draw: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': f'Error conducting draw: {str(e)}'
        })

def api_export_preselected_winners(request):
    """Export preselected winners to CSV"""
    try:
        # Similar filtering logic as api_preselected_daily_winners
        winners = PreselectedDailyWinner.objects.select_related(
            'cycle', 'cycle__equb', 'membership', 'membership__user'
        ).order_by('-created_at')
        
        # Apply filters (same as api_preselected_daily_winners)
        search = request.GET.get('search', '')
        status_filter = request.GET.get('status', '')
        equb_filter = request.GET.get('equb', '')
        
        if search:
            winners = winners.filter(
                Q(membership__user__full_name__icontains=search) |
                Q(membership__user__email__icontains=search)
            )
        
        if status_filter:
            winners = winners.filter(cycle__status=status_filter)
        
        if equb_filter:
            winners = winners.filter(cycle__equb_id=equb_filter)
        
        # Create CSV response
        import csv
        from django.http import HttpResponse
        
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="preselected_winners.csv"'
        
        writer = csv.writer(response)
        writer.writerow(['Order', 'Member Name', 'Member Email', 'Equb', 'Round', 'Cycle Status', 'Created Date'])
        
        for winner in winners:
            writer.writerow([
                winner.order,
                winner.membership.user.full_name,
                winner.membership.user.email,
                winner.cycle.equb.name_en,
                winner.cycle.round_number,
                winner.cycle.status,
                winner.created_at.strftime('%Y-%m-%d %H:%M:%S')
            ])
        
        return response
        
    except Exception as e:
        logger.error(f"Error exporting preselected winners: {str(e)}")
        return JsonResponse({
            'success': False,
            'message': 'Error exporting preselected winners'
        })

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _
from .models import (
    AdminUser, User, Equb, Cycle, Membership, 
    Payment, Draw, Transaction, Notification, AuditLog,Category,Organization,PreselectedDailyWinner
)

admin.site.register(Category)
admin.site.register(Organization)







@admin.register(AdminUser)
class AdminUserAdmin(UserAdmin):
    """Custom admin interface for AdminUser model"""
    
    list_display = ('email', 'full_name', 'role', 'is_active', 'email_verified', 'last_login_at', 'created_at')
    list_filter = ('role', 'is_active', 'email_verified', 'is_staff', 'is_superuser', 'created_at')
    search_fields = ('email', 'full_name', 'phone_number')
    ordering = ('-created_at',)
    readonly_fields = ('last_login_at', 'created_at', 'updated_at')
    
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Personal Info'), {'fields': ('full_name', 'phone_number', 'first_name', 'last_name')}),
        (_('Role and Permissions'), {
            'fields': ('role', 'permissions', 'groups', 'user_permissions')
        }),
        (_('Status'), {
            'fields': ('is_active', 'email_verified', 'is_staff', 'is_superuser')
        }),
        (_('Important Dates'), {
            'fields': ('last_login_at', 'created_at', 'updated_at')
        }),
        (_('Relationships'), {
            'fields': ('created_by',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'full_name', 'password1', 'password2', 'role', 'is_active', 'is_staff'),
        }),
    )
    
    filter_horizontal = ('groups', 'user_permissions')
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser and request.user.role != 'super_admin':
            # Non-super admins can only see users they created
            return qs.filter(created_by=request.user)
        return qs


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """Admin interface for regular Users"""
    
    list_display = ('email', 'full_name', 'phone_number', 'is_verified', 'last_login_at', 'created_at')
    list_filter = ('is_verified', 'language_pref', 'created_at')
    search_fields = ('email', 'full_name', 'phone_number')
    readonly_fields = ('created_at', 'updated_at', 'last_login_at')
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Personal Info'), {'fields': ('full_name', 'phone_number')}),
        (_('Location'), {
            'fields': ('user_region', 'user_zone', 'user_city', 'user_kebele')
        }),
        (_('Preferences'), {
            'fields': ('language_pref',)
        }),
        (_('Status'), {
            'fields': ('is_verified', 'last_login_at')
        }),
        (_('Timestamps'), {
            'fields': ('created_at', 'updated_at')
        }),
    )


class CycleInline(admin.TabularInline):
    """Inline display for Cycles within Equb"""
    model = Cycle
    extra = 0
    readonly_fields = ('start_date', 'end_date', 'status', 'total_collected')
    can_delete = False


class MembershipInline(admin.TabularInline):
    """Inline display for Memberships within Equb"""
    model = Membership
    extra = 0
    readonly_fields = ('join_date', 'status', 'has_won','is_robot')
    raw_id_fields = ('user',)


@admin.register(Equb)
class EqubAdmin(admin.ModelAdmin):
    """Admin interface for Equb model"""

    list_display = (
        'id',
        'name_en', 'equb_type', 'status', 'contribution_amount',
        'frequency', 'current_round', 'get_active_members_count',
        'next_draw_date', 'created_at','fee_percentage'
    )
    list_filter = ('status', 'equb_type', 'frequency', 'created_at')
    search_fields = ('name_en', 'description', 'invite_code')
    readonly_fields = (
          'invite_code',
        'created_at', 'updated_at',
    )
    raw_id_fields = ('admin_user',)
    date_hierarchy = 'created_at'

    fieldsets = (
        (None, {
            'fields': ('name_en', 'name_am', 'name_or', 'name_ti', 'equb_type', 'description')
        }),
        (_('Financial'), {
            'fields': ('contribution_amount', 'frequency')
        }),
        (_('Settings'), {
            'fields': ('max_participants', 'admin_user', 'status', 'organization')
        }),
        (_('Dates'), {
            'fields': ('start_date', 'first_draw_date', 'next_draw_date', 'end_date')
        }),
        (_('Progress'), {
            'fields': ('current_round', 'total_rounds')
        }),
        (_('System'), {
            'fields': ('invite_code', 'created_at', 'updated_at')
        }),
    )

    inlines = [CycleInline, MembershipInline]
    
    def get_active_members_count(self, obj):
        return obj.get_active_members_count()
    get_active_members_count.short_description = _('Active Members')
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser and hasattr(request.user, 'role'):
            # Non-super admins can only see equbs they manage
            return qs.filter(admin_user=request.user)
        return qs


# admin.py
from django.contrib import admin

class PreselectedDailyWinnerInline(admin.TabularInline):
    model = PreselectedDailyWinner
    extra = 7
    max_num = 7
    fields = ['order', 'membership']
    ordering = ['order']

@admin.register(Cycle)
class CycleAdmin(admin.ModelAdmin):
    list_display = ['equb', 'round_number', 'status', 'start_date', 'has_preselected_winner']
    list_filter = ['status', 'equb__frequency', 'equb']
    search_fields = ['equb__name_en']
    
    def get_inlines(self, request, obj=None):
        if obj and obj.equb.frequency == 'daily':
            return [PreselectedDailyWinnerInline]
        return []
    
    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if obj and obj.equb.frequency != 'daily':
            # Show single preselected_winner field for non-daily equbs
            if 'preselected_winner' not in fields:
                fields = list(fields) + ['preselected_winner']
        return fields
    
    def has_preselected_winner(self, obj):
        if obj.equb.frequency == 'daily':
            return obj.preselected_daily_winners.exists()
        return obj.preselected_winner is not None
    has_preselected_winner.boolean = True
    has_preselected_winner.short_description = 'Preselected'

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "preselected_winner":
            if obj_id := request.resolver_match.kwargs.get('object_id'):
                try:
                    cycle = Cycle.objects.get(id=obj_id)
                    # Only show eligible members for this cycle
                    eligible_members = cycle.get_eligible_members()
                    kwargs["queryset"] = eligible_members
                except Cycle.DoesNotExist:
                    pass
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

@admin.register(PreselectedDailyWinner)
class PreselectedDailyWinnerAdmin(admin.ModelAdmin):
    list_display = ['cycle', 'order', 'membership', 'user_name']
    list_filter = ['cycle__equb']
    ordering = ['cycle', 'order']
    
    def user_name(self, obj):
        return obj.membership.user.full_name
    user_name.short_description = 'User'


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    """Admin interface for Membership model"""
    
    list_display = ('id','user', 'equb', 'status', 'has_won', 'win_round', 'join_date')
    list_filter = ('status', 'has_won', 'join_date')
    search_fields = ('user__email', 'user__full_name', 'equb__name_en', 'participant_code')
    readonly_fields = ('join_date', 'participant_code')
    raw_id_fields = ('user', 'equb')
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser and hasattr(request.user, 'role'):
            # Filter memberships by equbs managed by the admin
            return qs.filter(equb__admin_user=request.user)
        return qs

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Admin interface for Payment model"""
    
    list_display = ('membership', 'round_number', 'amount', 'status', 'payment_date','payment_method')
    list_filter = ('status', 'payment_date')
    search_fields = ('membership__user__email', 'membership__equb__name_en')
    readonly_fields = ('payment_date', 'created_at')
    raw_id_fields = ('membership',)
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser and hasattr(request.user, 'role'):
            # Filter payments by equbs managed by the admin
            return qs.filter(membership__equb__admin_user=request.user)
        return qs


@admin.register(Draw)
class DrawAdmin(admin.ModelAdmin):
    """Admin interface for Draw model"""
    
    list_display = ('cycle', 'winner_user', 'amount', 'draw_date', 'status')
    list_filter = ('status', 'draw_date')
    search_fields = ('winner_user__email', 'cycle__equb__name_en')
    readonly_fields = ('draw_date', 'created_at', 'updated_at')
    raw_id_fields = ('cycle', 'winner_user')
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if not request.user.is_superuser and hasattr(request.user, 'role'):
            # Filter draws by equbs managed by the admin
            return qs.filter(cycle__equb__admin_user=request.user)
        return qs


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    """Admin interface for Transaction model"""
    
    list_display = ('user', 'type', 'amount', 'status', 'timestamp', 'reference_number')
    list_filter = ('type', 'status', 'timestamp')
    search_fields = ('user__email', 'reference_number', 'description')
    readonly_fields = ('timestamp', 'created_at', 'updated_at', 'reference_number')
    raw_id_fields = ('user', 'cycle', 'draw')
    date_hierarchy = 'timestamp'
    
    fieldsets = (
        (None, {'fields': ('user', 'amount', 'type', 'status')}),
        (_('Details'), {
            'fields': ('description', 'reference_number')
        }),
        (_('Related Objects'), {
            'fields': ('cycle', 'draw')
        }),
        (_('Timestamps'), {
            'fields': ('timestamp', 'created_at', 'updated_at')
        }),
    )


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Admin interface for Notification model"""
    
    list_display = ('user', 'type', 'channel', 'sms_status', 'created_at')
    list_filter = ('type', 'channel', 'sms_status', 'created_at')
    search_fields = ('user__email', 'message')
    readonly_fields = ('created_at',)
    raw_id_fields = ('user', 'related_equb', 'related_cycle', 'related_draw')
    
    fieldsets = (
        (None, {'fields': ('user', 'message', 'type', 'channel')}),
        (_('SMS Delivery'), {
            'fields': ('sms_status', 'sms_message_id', 'sms_retry_count')
        }),
        (_('Related Objects'), {
            'fields': ('related_equb', 'related_cycle', 'related_draw')
        }),
        (_('Timestamps'), {
            'fields': ('created_at',)
        }),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Admin interface for AuditLog model"""
    
    list_display = ('action', 'model_name', 'object_id', 'user', 'timestamp', 'ip_address')
    list_filter = ('action', 'model_name', 'timestamp')
    search_fields = ('user__email', 'object_id', 'model_name', 'details')
    readonly_fields = ('timestamp', 'id')
    raw_id_fields = ('user',)
    date_hierarchy = 'timestamp'
    
    fieldsets = (
        (None, {'fields': ('user', 'action', 'model_name', 'object_id')}),
        (_('Details'), {
            'fields': ('details', 'ip_address')
        }),
        (_('System'), {
            'fields': ('timestamp', 'id')
        }),
    )
    
    def has_add_permission(self, request):
        # Prevent manual creation of audit logs
        return False
    
    def has_change_permission(self, request, obj=None):
        # Prevent editing of audit logs
        return False
    
    def has_delete_permission(self, request, obj=None):
        # Only superusers can delete audit logs
        return request.user.is_superuser


# Customize admin site headers
admin.site.site_header = _('Equb Management System Administration')
admin.site.site_title = _('Equb Management System')
admin.site.index_title = _('Dashboard')
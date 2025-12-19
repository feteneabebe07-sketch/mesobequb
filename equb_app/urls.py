from django.urls import path, include
from . import views
app_name = 'equb_app'

urlpatterns = [
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('admin-portal/', views.admin_dashboard, name='admin_dashboard'),
    # Admin-area pages used by the sidebar/template
   
    path('admin-portal/users/', views.user_management, name='user_management'),
    path('admin-portal/equbs/', views.equbs_page, name='admin_equbs'),


   path('custom-admin/login/', views.admin_login, name='admin_login'),
    path('admin/signup/', views.admin_signup, name='admin_signup'),
    path('custom-admin/logout/', views.admin_logout, name='admin_logout'),
    path('custom-admin/logout/confirm/', views.logout_confirmation, name='logout_confirmation'),
    
   
    path('admin-portal/analytics/', views.analytics_page, name='analytics'),

    # API endpoints
    path('api/equbs/', views.api_equbs_list, name='api_equbs_list'),
    # Admin-specific list for equbs (matches admin-portal requests)
    path('admin-portal/api/equbs/', views.api_equbs_list, name='admin_api_equbs_list'),
    path('api/equbs/create/', views.api_equb_create, name='api_equb_create'),
    path('api/equbs/export/', views.api_equbs_export, name='api_equbs_export'),
    path('api/equbs/<str:equb_id>/', views.api_equb_detail, name='api_equb_detail'),
    path('admin-portal/api/equbs/<str:equb_id>/', views.api_equb_detail, name='admin_api_equb_detail'),
    path('api/equbs/<str:equb_id>/edit/', views.api_equb_edit, name='api_equb_edit'),
    path('api/equbs/<str:equb_id>/update/', views.api_equb_update, name='api_equb_update'),
    path('api/equbs/<str:equb_id>/update-status/', views.api_equb_update_status, name='api_equb_update_status'),

    path('admin-portal/notifications/', views.notifications_page, name='notifications'),
    path('api/notifications/send/', views.api_send_notification, name='api_send_notification'),
    path('api/notifications/mark-read/', views.api_mark_all_read, name='api_mark_all_read'),
    path('api/notifications/list/', views.api_notifications_list, name='api_notifications_list'),
    path('api/notifications/<str:notification_id>/retry-sms/', views.api_retry_sms, name='api_retry_sms'),
    path('api/notifications/stats/', views.api_notification_stats, name='api_notification_stats'),
    # Supporting data endpoints
    path('api/categories/', views.api_categories, name='api_categories'),
    path('api/organizations/', views.api_organizations, name='api_organizations'),
    path('api/equb-stats/', views.api_equb_stats, name='api_equb_stats'),
    path('api/categories/create/', views.api_category_create, name='api_category_create'),
    path('api/organizations/create/', views.api_organization_create, name='api_organization_create'),
    
    path('admin-portal/api/equbs/active/', views.api_equbs_active, name='api_equbs_active'),
    path('admin-portal/api/equbs/<str:equb_id>/eligible-members/', views.api_equb_eligible_members, name='api_equb_eligible_members'),
    path('admin-portal/api/equbs/<str:equb_id>/preselected-winners/', views.api_equb_preselected_winners, name='api_equb_preselected_winners'),
    path('admin-portal/api/equbs/<str:equb_id>/preselected-winners-list/', views.api_equb_preselected_winners_list, name='api_equb_preselected_winners_list'),
     
    # User API endpoints
    path('api/users/create/', views.api_create_user, name='api_create_user'),
    path('api/users/search/', views.search_users, name='search_users'),
    path('api/users/<str:user_id>/', views.get_user_details, name='get_user_details'),
    path('api/users/<str:user_id>/verify/', views.verify_user, name='verify_user'),
    
    # Export
    path('users/export/', views.export_users, name='export_users'),
path('api/payment-reminders/send/', views.api_send_payment_reminders, name='api_send_payment_reminders'),
path('api/equbs/<str:equb_id>/unpaid-members/', views.api_get_unpaid_members, name='api_get_unpaid_members'),
# Add these to your existing urlpatterns
path('admin-portal/api/cycles/active-with-preselected/', views.api_active_cycles_with_preselected, name='api_active_cycles_with_preselected'),
path('admin-portal/api/preselected-daily-winners/', views.api_preselected_daily_winners, name='api_preselected_daily_winners'),
path('admin-portal/api/cycles/<str:cycle_id>/remove-preselected-winner/', views.api_remove_preselected_winner, name='api_remove_preselected_winner'),
path('admin-portal/api/cycles/<str:cycle_id>/conduct-draw/', views.api_conduct_cycle_draw, name='api_conduct_cycle_draw'),
path('admin-portal/api/preselected-daily-winners/export/', views.api_export_preselected_winners, name='api_export_preselected_winners'),
     path('admin-portal/payments/', views.payments_page, name='admin_payments'),
    
    # Payments API endpoints
    path('admin-portal/api/payments/', views.api_payments_list, name='api_payments_list'),
    path('admin-portal/api/payments/<str:payment_id>/', views.api_payment_detail, name='api_payment_detail'),
    path('admin-portal/api/payments/<str:payment_id>/complete/', views.api_payment_complete, name='api_payment_complete'),
    path('admin-portal/api/payments/export/', views.api_payments_export, name='api_payments_export'),
    path('admin-portal/api/payments/stats/', views.api_payments_stats, name='api_payments_stats'),
   
    

    

    path('admin-portal/draws/', views.draws_page, name='admin_draws'),
    path('admin-portal/api/draws/', views.api_draws_list, name='api_draws_list'),
    path('admin-portal/api/draws/<str:draw_id>/', views.api_draw_detail, name='api_draw_detail'),
    path('admin-portal/api/equbs/<str:equb_id>/manual-draw/', views.api_manual_draw, name='api_manual_draw'),
    path('admin-portal/api/draws/stats/', views.api_draw_stats, name='api_draw_stats'),
    path('admin-portal/api/draws/upcoming/', views.api_upcoming_draws, name='api_upcoming_draws'),
    path('api/notifications/upcoming-draws/', views.api_upcoming_draws_2, name='api_notifications_draws'),
    path('admin-portal/api/draws/process-scheduled/', views.api_process_scheduled_draws, name='api_process_scheduled_draws'),
    path('admin-portal/api/draws/export/', views.api_export_draws, name='api_export_draws'),
path('admin-portal/api/payouts/bulk-process/', views.api_bulk_payout_process, name='api_bulk_payout_process'),
path('admin-portal/api/payouts/bulk-cancel/', views.api_bulk_payout_cancel, name='api_bulk_payout_cancel'),
path('admin-portal/api/analytics/commissions/', views.api_analytics_commissions, name='api_analytics_commissions'),
path('admin-portal/analytics/export/', views.admin_analytics_export, name='admin_analytics_export'),


path('api/equbs/<str:equb_id>/members/', views.equb_members, name='equb_members'),
    path('api/equbs/<str:equb_id>/add-member/', views.add_member_to_equb, name='add_member_to_equb'),
    path('api/equbs/<str:equb_id>/remove-member/<str:membership_id>/', views.remove_member_from_equb, name='remove_member_from_equb'),
    path('admin-portal/payouts/', views.payouts_page, name='admin_payouts'),
    path('api/categories/<str:category_id>/edit/', views.api_category_edit, name='api_category_edit'),
path('api/categories/<str:category_id>/', views.api_category_detail, name='api_category_detail'),
path('admin-portal/api/equbs/<str:equb_id>/fee/', views.api_equb_detail_for_fee, name='api_equb_fee'),
# Organization URLs  
path('api/organizations/<str:organization_id>/edit/', views.api_organization_edit, name='api_organization_edit'),
path('api/organizations/<str:organization_id>/', views.api_organization_detail, name='api_organization_detail'),
    # Payouts API endpoints
    path('admin-portal/api/payouts/', views.api_payouts_list, name='api_payouts_list'),
    path('admin-portal/api/payouts/create/', views.api_payout_create, name='api_payout_create'),
    path('admin-portal/api/payouts/<str:payout_id>/', views.api_payout_detail, name='api_payout_detail'),
    path('admin-portal/api/payouts/<str:payout_id>/process/', views.api_payout_process, name='api_payout_process'),
    path('admin-portal/api/payouts/<str:payout_id>/cancel/', views.api_payout_cancel, name='api_payout_cancel'),
    path('admin-portal/api/payouts/export/', views.api_payouts_export, name='api_payouts_export'),
    path('admin-portal/api/payouts/available-winners/', views.api_available_winners, name='api_available_winners'),


    

]

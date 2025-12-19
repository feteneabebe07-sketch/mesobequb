from django.db import transaction
import random
from django.contrib.auth.models import AbstractUser, BaseUserManager, AbstractBaseUser, PermissionsMixin
from django.db import models, transaction
from django.db.models import Sum
from django.utils.translation import gettext_lazy as _
from django.conf import settings
import uuid
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.models import Group, Permission
from django.contrib.auth.hashers import make_password
import logging
def generate_hex_uuid():
    return uuid.uuid4().hex
logger = logging.getLogger(__name__)
class CustomUserManager(BaseUserManager):
    """Custom user manager where email is the unique identifier for authentication."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        """Create and save a User with the given email and password."""
        if not email:
            raise ValueError("The given email must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """Create and save a regular user with the given email and password."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        """Create and save a SuperUser with the given email and password."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)

class AdminUser(AbstractUser):
    """Enhanced AdminUser model using Django's built-in AbstractUser for admin side operations."""
    
    # Remove the default username field and make email the primary identifier
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    username = None
    email = models.EmailField(_('email address'), unique=True, null=False, blank=False)
    
    # Additional fields specific to admin users
    full_name = models.CharField(_('full name'), max_length=255, null=False, blank=False)
    phone_number = models.CharField(_('phone number'), max_length=20, blank=True, null=True)
    
    # Role field with choices for different admin types
    ROLE_CHOICES = [
        ('super_admin', 'Super Administrator'),
        ('cashier', 'Cashier'),
    ]
    role = models.CharField(_('role'), max_length=20, choices=ROLE_CHOICES, default='admin')
    
    # JSON field for additional permissions (requires PostgreSQL or Django 3.1+)
    permissions = models.JSONField(_('permissions'), null=True, blank=True, default=dict)
    
    # Self-referential relationship (Admin created by another Admin)
    created_by = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_admins',
        verbose_name=_('created by')
    )
    
    # Status fields
    is_active = models.BooleanField(_('active'), default=True)
    email_verified = models.BooleanField(_('email verified'), default=False)
    
    # Timestamps
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)
    last_login_at = models.DateTimeField(_('last login at'), null=True, blank=True)
    
    # Set email as the username field
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']
    
    objects = CustomUserManager()

    class Meta:
        db_table = 'admin_users'
        verbose_name = _('Admin User')
        verbose_name_plural = _('Admin Users')
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['role']),
            models.Index(fields=['is_active']),
            models.Index(fields=['created_at']),
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.full_name} ({self.email})"

    @property
    def is_super_admin(self):
        return self.role == 'super_admin' or self.is_superuser

    @property
    def is_administrator(self):
        return self.role == 'admin'

    @property
    def is_moderator(self):
        return self.role == 'moderator'

    @property
    def is_support_staff(self):
        return self.role == 'support'

    def get_display_role(self):
        return dict(self.ROLE_CHOICES).get(self.role, self.role)

    def has_permission(self, permission_code):
        """Check if admin has specific permission from JSON permissions field"""
        if self.is_super_admin:
            return True
        
        if not self.permissions:
            return False
            
        # Check if permission exists in the JSON permissions
        return self.permissions.get(permission_code, False)

    def set_permission(self, permission_code, value=True):
        """Set a specific permission in the JSON permissions field"""
        if not self.permissions:
            self.permissions = {}
        
        self.permissions[permission_code] = value
        self.save(update_fields=['permissions', 'updated_at'])

    def get_managed_equbs(self):
        """Get all equbs managed by this admin user"""
        from django.db.models import Q
        return Equb.objects.filter(
            Q(admin_user=self) | 
            Q(memberships__user=self, memberships__status='active')
        ).distinct()

    def can_manage_equb(self, equb):
        """Check if this admin can manage a specific equb"""
        if self.is_super_admin:
            return True
            
        return equb.admin_user == self

    def save(self, *args, **kwargs):
        # Ensure email is normalized
        self.email = self.__class__.objects.normalize_email(self.email)
        
        # Set full_name from first_name + last_name if not provided
        if not self.full_name and (self.first_name or self.last_name):
            self.full_name = f"{self.first_name} {self.last_name}".strip()
        
        super().save(*args, **kwargs)
class User(models.Model):
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20, blank=True)
    is_verified = models.BooleanField(default=False)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True,null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    language_pref = models.CharField(max_length=10, default='am')
    user_region = models.CharField(max_length=100, blank=True)
    user_city = models.CharField(max_length=100, blank=True)
    user_kebele = models.CharField(max_length=100, blank=True)
    password = models.CharField(max_length=128)
    user_zone = models.CharField(max_length=100, blank=True, null=True)
    
    class Meta:
        db_table = 'users'
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['is_verified']),
        ]
        
    def __str__(self):
        # Prefer full name when available, otherwise show email or phone
        if getattr(self, 'full_name', None):
            return f"{self.full_name} ({self.email})"
        if getattr(self, 'email', None):
            return self.email
        return self.phone_number or f"User {self.id}"

class Category(models.Model):
    """Category model for Equb classification with multi-language support"""
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    name_en = models.CharField(_('name english'), max_length=255)
    name_or = models.CharField(_('name oromo'), max_length=255, blank=True, null=True)
    name_ti = models.CharField(_('name tigrigna'), max_length=255, blank=True, null=True)
    name_am = models.CharField(_('name amharic'), max_length=255, blank=True, null=True)
    icon = models.CharField(_('icon class'), max_length=100, help_text=_('Font Awesome icon class e.g., fas fa-building'))
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)

    class Meta:
        db_table = 'categories'
        verbose_name = _('Category')
        verbose_name_plural = _('Categories')

    def __str__(self):
        return self.name_en

    def get_name_by_language(self, language_code='en'):
        """Get category name based on language preference"""
        name_map = {
            'en': self.name_en,
            'or': self.name_or,
            'ti': self.name_ti,
            'am': self.name_am,
        }
        return name_map.get(language_code, self.name_en)


class Organization(models.Model):
    """Organization model that can own multiple Equbs"""
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    name = models.CharField(_('organization name'), max_length=255)
    code = models.CharField(_('organization code'), max_length=50, unique=True)
    logo = models.ImageField(
        _('organization logo'), 
        upload_to='organization_logos/', 
        null=True, 
        blank=True,
        help_text=_('Upload organization logo image')
    )
    description = models.TextField(_('description'), blank=True, null=True)
    is_active = models.BooleanField(_('active'), default=True)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        db_table = 'organizations'
        verbose_name = _('Organization')
        verbose_name_plural = _('Organizations')
        indexes = [
            models.Index(fields=['code']),
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return self.name
    def save(self, *args, **kwargs):
        if not self.code:
            self.code = uuid.uuid4().hex[:4].upper()
        super().save(*args, **kwargs)

    def get_active_equbs_count(self):
        """Get count of active equbs for this organization"""
        return self.equbs.filter(status='active').count()


class Equb(models.Model):
    FREQUENCY_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ]
    
    STATUS_CHOICES = [
        ('forming', 'Forming'),
        ('active', 'Active'),
        ('completed', 'Completed'),
    ]
   
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    name_en = models.CharField(_('name english'), max_length=255)
    name_or = models.CharField(_('name oromo'), max_length=255, blank=True, null=True)
    name_ti = models.CharField(_('name tigrigna'), max_length=255, blank=True, null=True)
    name_am = models.CharField(_('name amharic'), max_length=255, blank=True, null=True)
    equb_type = models.ForeignKey(
        Category, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        verbose_name=_('equb category')
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='equbs',
        verbose_name=_('organization'),
        
    )
    fee_percentage = models.DecimalField(
        _('platform fee percentage'),
        max_digits=5, 
        decimal_places=2, 
        default=2.00,
        help_text=_('Platform commission percentage (e.g., 2.50 for 2.5%)')
    )
    
    description = models.TextField(blank=True)
    contribution_amount = models.DecimalField(max_digits=12, decimal_places=2)
    frequency = models.CharField(max_length=10, choices=FREQUENCY_CHOICES)
    start_date = models.DateTimeField()
    admin_user = models.ForeignKey(AdminUser, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='forming')
    max_participants = models.PositiveIntegerField(default=20)
    current_round = models.PositiveIntegerField(default=0)
    total_rounds = models.PositiveIntegerField(default=0)
    invite_code = models.CharField(max_length=6, unique=True, blank=True)
    
    first_draw_date = models.DateTimeField(null=True, blank=True)
    next_draw_date = models.DateTimeField(null=True, blank=True)
    
    end_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'equbs'

    def __str__(self):
        return self.name_en

    def save(self, *args, **kwargs):
        if not self.invite_code:
            self.invite_code = uuid.uuid4().hex[:6].upper()
        super().save(*args, **kwargs)

    def calculate_next_draw_date(self):
        """Calculate next draw date based on frequency and current round"""
        if not self.first_draw_date:
            return None
        
        # For daily Equb (weekly draws with 7 winners)
        if self.frequency == 'daily':
            # Each round represents one week, so add 7 days for each round
            days_to_add = 7 * (self.current_round - 1)
            return self.first_draw_date + timedelta(days=days_to_add)
        
        # For weekly Equb (weekly draws with 1 winner)
        elif self.frequency == 'weekly':
            weeks_to_add = self.current_round - 1
            return self.first_draw_date + timedelta(weeks=weeks_to_add)
        
        # For monthly Equb (monthly draws with 1 winner)
        elif self.frequency == 'monthly':
            # Approximate month as 30 days
            days_to_add = 30 * (self.current_round - 1)
            return self.first_draw_date + timedelta(days=days_to_add)
        
        return None

    def get_frequency_delta(self):
        """Get timedelta based on frequency - used for cycle duration"""
        if self.frequency == 'daily':
            # Daily equb cycles last 1 week (7 days)
            return timedelta(days=7)
        elif self.frequency == 'weekly':
            return timedelta(weeks=1)
        elif self.frequency == 'monthly':
            return timedelta(days=30)  # simple approximation
        return timedelta(days=1)

    def get_next_draw_date(self):
        """Get the actual next draw date for the current round"""
        if self.status != 'active':
            return None
            
        if self.current_round == 0:
            return self.first_draw_date
            
        return self.calculate_next_draw_date()

    @transaction.atomic
    def activate_equb(self):
        if self.status != 'forming':
            return False
            
        active_members = self.memberships.filter(status='active').count()
        if active_members < self.max_participants:
            return False

        self.status = 'active'
        
        # Calculate total rounds based on frequency
        if self.frequency == 'daily':
            # For daily Equbs with 7 winners per week: total_rounds = ceil(total_members / 7)
            self.total_rounds = (active_members + 6) // 7  # Ceiling division
            logger.info(f"📊 Daily Equb: {active_members} members, {self.total_rounds} rounds (7 winners per week)")
        else:
            # For weekly/monthly, total rounds = total members (1 winner per round)
            self.total_rounds = active_members
        
        self.current_round = 1
        
        # Determine and set next draw date
        now = timezone.now()
        if self.first_draw_date:
            # If first_draw_date is explicitly set, use it for next_draw_date
            self.next_draw_date = self.first_draw_date
        else:
            # If no explicit first_draw_date, calculate one
            if getattr(self, 'start_date', None) and self.start_date > now:
                cycle_start = self.start_date
            else:
                cycle_start = now + self.get_frequency_delta()
            
            # Set both first_draw_date and next_draw_date
            self.first_draw_date = cycle_start
            self.next_draw_date = cycle_start

        # Persist equb state before creating related cycle
        self.save()

        # Create first cycle with the correct start date
        Cycle.objects.create(
            equb=self,
            round_number=1,
            start_date=self.next_draw_date,  # Use the calculated next draw date
            status='active'
        )
        return True

    def member_list(self):
        return self.memberships.filter(status='active').select_related('user')

    def get_active_members_count(self):
        return self.memberships.filter(status='active').count()

    def update_next_draw_date(self):
        """Update next_draw_date after each draw - FIXED for daily Equb"""
        if self.status == 'active':
            self.next_draw_date = self.calculate_next_draw_date()
            self.save(update_fields=['next_draw_date', 'updated_at'])
            return self.next_draw_date
        return None
class Membership(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('pending', 'Pending'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    equb = models.ForeignKey(Equb, on_delete=models.CASCADE, related_name='memberships')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active')
    join_date = models.DateTimeField(auto_now_add=True)
    has_won = models.BooleanField(default=False)
    win_round = models.PositiveIntegerField(null=True, blank=True)
    participant_code = models.CharField(max_length=50, blank=True)
    is_robot = models.BooleanField(default=False)

    class Meta:
        db_table = 'memberships'
        unique_together = ('user', 'equb')

    def save(self, *args, **kwargs):
        if not self.participant_code:
            self.participant_code = f"{self.equb.invite_code}-{uuid.uuid4().hex[:6].upper()}"
        
        super().save(*args, **kwargs)
        
        # Activate equb if enough members
        if self.status == 'active' and self.equb.status == 'forming':
            self.equb.activate_equb()
    def __str__(self):
        return f"{self.user.full_name} in {self.equb.name_en}"
class Cycle(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('completed', 'Completed'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    equb = models.ForeignKey(Equb, on_delete=models.CASCADE, related_name='cycles')
    round_number = models.PositiveIntegerField(default=1)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active')
    total_collected = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    preselected_winner = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='preselected_for_cycle'
    )

    class Meta:
        db_table = 'cycles'
        unique_together = ('equb', 'round_number')

    def save(self, *args, **kwargs):
        self.total_collected = self.equb.contribution_amount * self.equb.max_participants
        # Ensure round_number is set
        if not self.round_number:
            # Get the next round number for this equb
            last_cycle = Cycle.objects.filter(equb=self.equb).order_by('-round_number').first()
            self.round_number = last_cycle.round_number + 1 if last_cycle else 1
        
        # Auto-calculate end date based on equb frequency
        if not self.end_date and self.equb:
            self.end_date = self.start_date + self.equb.get_frequency_delta()
        super().save(*args, **kwargs)

    
    def get_eligible_members(self):
        if self.equb.frequency == 'daily':
            # Daily equb: Each cycle round is one week
            # Calculate payment round range for this cycle week
            
            # Round 1: payment rounds 1-7
            # Round 2: payment rounds 8-10 (for 10-member example)
            start_payment_round = (self.round_number - 1) * 7 + 1
            end_payment_round = min(
                start_payment_round + 6,  # +6 to get 7 total (1-7, 8-14, etc.)
                self.equb.max_participants  # Don't exceed total members
            )
            
            # For daily equb: must have ALL 7 payments for that week
            required_payments = min(7, end_payment_round - start_payment_round + 1)
            
            eligible_members = self.equb.memberships.filter(
                status='active',
                has_won=False
            ).annotate(
                payments_this_week=models.Count(
                    'payment',
                    filter=models.Q(
                        payment__round_number__range=(start_payment_round, end_payment_round),
                        payment__status='completed'
                    )
                )
            ).filter(
                models.Q(is_robot=True) |
                models.Q(payments_this_week__gte=required_payments)
            )
            
            return eligible_members
        else:
            # Weekly/monthly logic (unchanged) - single payment per round
            eligible_members = self.equb.memberships.filter(
                status='active',
                has_won=False
            ).filter(
                models.Q(is_robot=True) |
                models.Q(
                    payment__round_number=self.round_number,  # Single round payment
                    payment__status='completed'
                )
            ).distinct()
        
        return eligible_members

    
    @transaction.atomic
    def conduct_draw(self):
        """
        Professional raffle system: Use admin-selected winners if available,
        otherwise fall back to random selection.
        """
        logger.info(f"🔄 Starting conduct_draw for cycle {self.id}, round {self.round_number}")

        if self.status == 'completed':
            logger.warning("❌ Cycle already completed")
            return None

        try:
            # Calculate total collected
            total_collected = Payment.objects.filter(
                membership__equb=self.equb,
                round_number=self.round_number,
                status='completed'
            ).aggregate(total=models.Sum('amount'))['total'] or 0

            logger.info(f"💰 Total collected: {total_collected}")
            self.total_collected = total_collected
            self.save()

            # Get eligible members
            eligible_members = self.get_eligible_members()
            eligible_members_list = list(eligible_members)
            
            if not eligible_members_list:
                logger.warning("❌ No eligible members found")
                return None

            logger.info(f"🎲 Eligible members: {[m.user.full_name for m in eligible_members_list]}")

            # ========================================================
            # DAILY EQUB MODE → 7 WINNERS
            # ========================================================
            if self.equb.frequency == "daily":
                # Check for admin-preselected winners
                preselected_winners = list(self.preselected_daily_winners.select_related('membership', 'membership__user').order_by('order'))
                
                if preselected_winners:
                    # Use admin's preselected winners
                    selected_winners = [pw.membership for pw in preselected_winners]
                    logger.info(f"🎯 DAILY EQUB: Using admin-preselected winners: {[w.user.full_name for w in selected_winners]}")
                else:
                    # Fall back to random selection
                    winners_to_select = min(7, len(eligible_members_list))
                    selected_winners = random.sample(eligible_members_list, winners_to_select)
                    logger.info(f"🎲 DAILY EQUB: Randomly selected {winners_to_select} winners")

                draw_records = []
                split_amount = total_collected / len(selected_winners) if selected_winners else 0

                # Create draw records and mark winners
                for idx, winner_membership in enumerate(selected_winners, start=1):
                    draw = Draw.objects.create(
                        cycle=self,
                        winner_user=winner_membership.user,
                        amount=self.equb.max_participants*self.equb.contribution_amount,
                        round_number=self.round_number,
                        equb=self.equb,
                        status='completed'
                    )
                    draw_records.append(draw)

                    # Mark membership winner
                    winner_membership.has_won = True
                    winner_membership.win_round = self.round_number
                    winner_membership.save()
                    logger.info(f"🏆 Marked winner #{idx}: {winner_membership.user.full_name}")

                # Mark cycle as completed
                self.status = 'completed'
                self.end_date = timezone.now()
                self.save()

                # Prepare next cycle or finish equb
                if self.round_number >= self.equb.total_rounds:
                    self.equb.status = 'completed'
                    self.equb.next_draw_date = None
                else:
                    self.equb.current_round += 1
                    self.equb.update_next_draw_date()
                    Cycle.objects.create(
                        equb=self.equb,
                        round_number=self.equb.current_round,
                        start_date=timezone.now(),
                        status='active'
                    )

                self.equb.save()
                logger.info("🎯 DAILY EQUB draw finished successfully")
                return draw_records

            # ========================================================
            # WEEKLY / MONTHLY EQUB → SINGLE WINNER
            # ========================================================
            else:
                # Check for admin-preselected winner
                if self.preselected_winner and self.preselected_winner in eligible_members_list:
                    winner_membership = self.preselected_winner
                    logger.info(f"🎯 Using admin-preselected winner: {winner_membership.user.full_name}")
                else:
                    if self.preselected_winner:
                        logger.warning("⚠️ Admin-preselected winner is not eligible; falling back to random")
                    winner_membership = random.choice(eligible_members_list)
                    logger.info(f"🎲 Randomly selected winner: {winner_membership.user.full_name}")

                draw = Draw.objects.create(
                    cycle=self,
                    winner_user=winner_membership.user,
                    amount=self.equb.max_participants*self.equb.contribution_amount,
                    round_number=self.round_number,
                    equb=self.equb,
                    status='completed'
                )

                # Mark winner
                winner_membership.has_won = True
                winner_membership.win_round = self.round_number
                winner_membership.save()

                # Complete cycle
                self.status = 'completed'
                self.end_date = timezone.now()
                self.save()

                # Next cycle or finish equb
                if self.round_number >= self.equb.total_rounds:
                    self.equb.status = 'completed'
                    self.equb.next_draw_date = None
                else:
                    self.equb.current_round += 1
                    self.equb.update_next_draw_date()
                    Cycle.objects.create(
                        equb=self.equb,
                        round_number=self.equb.current_round,
                        start_date=timezone.now(),
                        status='active'
                    )

                self.equb.save()
                logger.info("🎯 Single-winner draw complete")
                return draw

        except Exception as e:
            logger.error(f"💥 Error in conduct_draw: {str(e)}", exc_info=True)
            raise

    def __str__(self):
        return f"{self.equb.name_en} - Round {self.round_number}"



class Payment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    round_number = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    payment_date = models.DateTimeField(auto_now_add=True)
    reference_id = models.CharField(max_length=100, blank=True,unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    payment_method=models.CharField(max_length=50)

    class Meta:
        db_table = 'payments'
        unique_together = ('membership', 'round_number')

class Draw(models.Model):
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    cycle = models.ForeignKey(Cycle, on_delete=models.CASCADE, related_name='draws')
    winner_user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    draw_date = models.DateTimeField(auto_now_add=True)
    round_number = models.PositiveIntegerField(blank=True, null=True)
    equb=models.ForeignKey(Equb, on_delete=models.CASCADE, null=True, blank=True)
    status = models.CharField(max_length=10, default='completed')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        db_table = 'draws'


class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('contribution', 'Contribution'),
        ('payout', 'Payout'),
        ('refund', 'Refund'),
        ('withdrawal', 'Withdrawal'),
        ('deposit', 'Deposit'),
        ('fee', 'Fee'),
    ]

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    type = models.CharField(max_length=15, choices=TRANSACTION_TYPES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    description = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    cycle = models.ForeignKey(Cycle, on_delete=models.SET_NULL, null=True, blank=True)
    draw = models.ForeignKey(Draw, on_delete=models.SET_NULL, null=True, blank=True)
    reference_number = models.CharField(max_length=100, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True,null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'transactions'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['user', 'timestamp']),
            models.Index(fields=['type', 'status']),
            models.Index(fields=['reference_number']),
        ]

    def __str__(self):
        return f"{self.type} - {self.amount} - {self.user.email}"

    def save(self, *args, **kwargs):
        if not self.reference_number:
            self.reference_number = f"TX-{uuid.uuid4().hex[:12].upper()}"
        super().save(*args, **kwargs)


class Notification(models.Model):
    NOTIFICATION_TYPES = [
        ('info', 'Information'),
        ('alert', 'Alert'),
        ('reminder', 'Reminder'),
        ('payment', 'Payment'),
        ('draw', 'Draw'),
    ]

    DELIVERY_CHANNELS = [
        ('app', 'In-App'),
        ('sms', 'SMS'),
        ('both', 'App + SMS'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    message_en = models.TextField(_('message english'), blank=True)
    message_am = models.TextField(_('message amharic'), blank=True, null=True)
    message_or = models.TextField(_('message oromo'), blank=True, null=True)
    message_ti = models.TextField(_('message tigrigna'), blank=True, null=True)

    type = models.CharField(max_length=10, choices=NOTIFICATION_TYPES, default='info')
    channel = models.CharField(max_length=10, choices=DELIVERY_CHANNELS, default='app')
    is_read = models.BooleanField(default=False)

    # SMS delivery fields
    sms_status = models.CharField(max_length=20, blank=True, null=True)  # pending, sent, failed
    sms_message_id = models.CharField(max_length=100, blank=True, null=True)
    sms_retry_count = models.PositiveIntegerField(default=0, null=True)

    # Relations
    related_equb = models.ForeignKey("Equb", on_delete=models.CASCADE, null=True, blank=True)
    related_cycle = models.ForeignKey("Cycle", on_delete=models.CASCADE, null=True, blank=True)
    related_draw = models.ForeignKey("Draw", on_delete=models.CASCADE, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.type} - {self.user.email}"

    def save(self, *args, **kwargs):
        """Auto-fill missing message in user's preferred language."""
        if not self.get_message_for_language(self.user.language_pref):
            # If message for user's language is empty, fallback to English
            setattr(self, f"message_{self.user.language_pref}", self.message_en)

        super().save(*args, **kwargs)

    # ----------------------------------------------------------------------

    def get_message_for_language(self, language_code='en'):
        """Returns the message based on user language, with fallback to English."""
        msg = {
            'en': self.message_en,
            'am': self.message_am,
            'or': self.message_or,
            'ti': self.message_ti,
        }.get(language_code)

        # Fallback handling
        if msg:
            return msg
        return self.message_en or ""   # final fallback

    # ----------------------------------------------------------------------

    def render_message_with_variables(self, language_code='en', variables=None):
        """Replaces [placeholders] with actual values in message."""
        message = self.get_message_for_language(language_code)

        if variables:
            for key, value in variables.items():
                message = message.replace(f'[{key}]', str(value))

        return message



class Payout(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    draw = models.ForeignKey(Draw, on_delete=models.CASCADE, related_name='payouts')
    recipient = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name='payouts_received')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    processed_date = models.DateTimeField(null=True, blank=True)
    transaction = models.ForeignKey(Transaction, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    collateral=models.FileField(upload_to='payout_collaterals/', null=True, blank=True)
    gross_amount = models.DecimalField(max_digits=10, decimal_places=2)
    fee_amount = models.DecimalField(max_digits=10, decimal_places=2)
    net_amount = models.DecimalField(max_digits=10, decimal_places=2)
    fee_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.0)

    class Meta:
        db_table = 'payouts'
        indexes = [
            models.Index(fields=['draw']),
            models.Index(fields=['recipient']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Payout for {self.recipient.user.full_name} - {self.amount}"


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('create', 'Create'),
        ('update', 'Update'),
        ('delete', 'Delete'),
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('payment', 'Payment'),
        ('draw', 'Draw'),
        ('task', 'Automated Task'),
    ]

    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    model_name = models.CharField(max_length=50)
    object_id = models.CharField(max_length=36)
    details = models.JSONField(default=dict)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['user', 'timestamp']),
            models.Index(fields=['model_name', 'object_id']),
        ]

    def __str__(self):
        return f"{self.action} - {self.model_name} - {self.user.email if self.user else 'System'}"
class PreselectedDailyWinner(models.Model):
    """Stores 7 preselected winners for daily equb cycles"""
    id = models.CharField(
    max_length=32,
    primary_key=True,
    default=generate_hex_uuid,
    editable=False
)
    cycle = models.ForeignKey(Cycle, on_delete=models.CASCADE, related_name='preselected_daily_winners')
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=1)  # which winner #1..7
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'preselected_daily_winners'
        unique_together = ('cycle', 'order')
        ordering = ['order']
        
    def __str__(self):
        return f"Winner #{self.order}: {self.membership.user.full_name}"
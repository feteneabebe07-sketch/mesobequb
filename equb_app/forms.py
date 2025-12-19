from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.core.exceptions import ValidationError
from .models import AdminUser

class AdminUserCreationForm(UserCreationForm):
    """Form for creating new admin users"""
    
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter email address'
        }),
        help_text='Required. Enter a valid email address.'
    )
    
    full_name = forms.CharField(
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter full name'
        }),
        help_text='Enter your full name as it should appear in the system.'
    )
    
    phone_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': '+251 ...'
        })
    )
    
    role = forms.ChoiceField(
        choices=AdminUser.ROLE_CHOICES,
        initial='admin',
        widget=forms.Select(attrs={
            'class': 'form-select'
        })
    )
    
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Create password'
        }),
        help_text='''
        <ul class="text-xs text-gray-400 mt-1 space-y-1">
            <li>• At least 8 characters</li>
            <li>• Include letters and numbers</li>
            <li>• Can include special characters</li>
        </ul>
        '''
    )
    
    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Confirm password'
        }),
        help_text='Enter the same password as before for verification.'
    )

    class Meta:
        model = AdminUser
        fields = ('email', 'full_name', 'phone_number', 'role', 'password1', 'password2')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Remove the default help text for passwords
        self.fields['password1'].help_text = self.fields['password1'].help_text
        self.fields['password2'].help_text = self.fields['password2'].help_text
        
        # Make email field required and unique
        self.fields['email'].required = True
    
    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            email = AdminUser.objects.normalize_email(email)
            if AdminUser.objects.filter(email=email).exists():
                raise ValidationError('An admin account with this email already exists.')
        return email
    
    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        
        if password1 and password2 and password1 != password2:
            raise ValidationError("Passwords don't match")
        
        return password2
    
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.full_name = self.cleaned_data['full_name']
        user.phone_number = self.cleaned_data['phone_number']
        user.role = self.cleaned_data['role']
        
        if commit:
            user.save()
        return user

class AdminAuthenticationForm(AuthenticationForm):
    """Custom authentication form for AdminUser"""
    
    username = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'admin@equb.com'
        })
    )
    
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your password'
        })
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Email Address'





# Create forms.py in your app directory

from django import forms
from .models import Equb, User

class NotificationForm(forms.Form):
    RECIPIENT_CHOICES = [
        ('all', 'All Users'),
        ('equb', 'Specific Equb'),
        ('user', 'Specific User'),
    ]
    
    NOTIFICATION_TYPES = [
        ('info', 'Information'),
        ('alert', 'Alert'),
        ('reminder', 'Reminder'),
        ('payment', 'Payment'),
        ('draw', 'Draw'),
    ]
    
    CHANNEL_CHOICES = [
        ('app', 'App Only'),
        ('sms', 'SMS Only'),
        ('both', 'Both App and SMS'),
    ]
    
    recipient_type = forms.ChoiceField(
        choices=RECIPIENT_CHOICES,
        initial='all',
        widget=forms.Select(attrs={'class': 'glass-card p-3 rounded-xl border-none outline-none w-full'})
    )
    
    equb = forms.ModelChoiceField(
        queryset=Equb.objects.all(),
        required=False,
        widget=forms.Select(attrs={'class': 'glass-card p-3 rounded-xl border-none outline-none w-full'})
    )
    
    user = forms.ModelChoiceField(
        queryset=User.objects.all(),
        required=False,
        widget=forms.Select(attrs={'class': 'glass-card p-3 rounded-xl border-none outline-none w-full'})
    )
    
    notification_type = forms.ChoiceField(
        choices=NOTIFICATION_TYPES,
        initial='info',
        widget=forms.Select(attrs={'class': 'glass-card p-3 rounded-xl border-none outline-none w-full'})
    )
    
    channel = forms.ChoiceField(
        choices=CHANNEL_CHOICES,
        initial='app',
        widget=forms.Select(attrs={'class': 'glass-card p-3 rounded-xl border-none outline-none w-full'})
    )
    
    message = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'w-full glass-card p-3 rounded-xl border-none outline-none h-24',
            'placeholder': 'Enter notification message...'
        })
    )
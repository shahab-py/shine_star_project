from jalali_suite.forms import JalaliDateField
from jalali_suite.widgets import JalaliDateWidget
from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import User
from django.core.exceptions import ValidationError


class UserRegistrationForm(UserCreationForm):
    username = forms.CharField(label="نام کاربری", widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'مثلاً: star_user'}))
    email = forms.EmailField(
        label="ایمیل (اختیاری)",
        required=False,
        empty_value=None,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'example@mail.com'
        })
    )
    first_name = forms.CharField(label="نام", widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'نام خود را وارد کنید'}))
    last_name = forms.CharField(label="نام خانوادگی", widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'نام خانوادگی را وارد کنید'}))
    phone_number = forms.CharField(label="شماره موبایل", widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '۰۹۱۲XXXXXXX'}))
    bio = forms.CharField(label="درباره من", widget=forms.Textarea(attrs={
        'class': 'form-control', 
        'placeholder': 'کمی درباره خودتان بنویسید...',
        'rows': 3
    }), required=False)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'phone_number', 'bio')
    password1 = forms.CharField(label="رمز عبور", widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    password2 = forms.CharField(label="تکرار رمز عبور", widget=forms.PasswordInput(attrs={'class': 'form-control'}))

    def clean_email(self):
        email = self.cleaned_data.get('email')
        return email or None

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number', '').strip()

        if not phone.isdigit() or len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError(
                'شماره موبایل باید ۱۱ رقم و با 09 شروع شود.'
            )

        return phone

    def validate_unique(self):
        if not self.cleaned_data.get('email'):
            self.instance.email = None

        super().validate_unique()

class CustomLoginForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'نام کاربری یا ایمیل'
        }),
        label='نام کاربری'
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'رمز عبور',
            'id': 'id_password'
        }),
        label='رمز عبور'
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.error_messages = {
            'inactive': 'این حساب کاربری غیرفعال است.',
            'bad_credentials': 'نام کاربری یا رمز عبور اشتباه است.',
            'none': 'لطفاً نام کاربری و رمز عبور را وارد کنید.',
        }
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)

        if not user.is_verified:
            raise ValidationError(
                "ابتدا شماره موبایل خود را تأیید کنید.",
                code="unverified",
            )


class UserUpdateForm(forms.ModelForm):
    birth_date = JalaliDateField(
        required=False,
        label="تاریخ تولد",
        widget=JalaliDateWidget(
            attrs={
                'class': 'form-control jalali-suite-date',
                'data-jalali-datepicker': 'true',
                'placeholder': 'برای انتخاب تاریخ کلیک کنید',
                'autocomplete': 'off',
                'readonly': 'readonly',
            }
        )
    )
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone_number', 'bio', 'birth_date', 'profile_picture']
        labels = {
            'first_name': 'نام',
            'last_name': 'نام خانوادگی',
            'email': 'ایمیل',
            'phone_number': 'شماره موبایل',
            'bio': 'درباره من',
            'birth_date': 'تاریخ تولد',
            'profile_picture': 'تصویر پروفایل',
        }

    def clean_email(self):
        email = self.cleaned_data.get('email')
        return email or None
        
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'نام خود را وارد کنید'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'نام خانوادگی را وارد کنید'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'example@mail.com'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '۰۹۱۲XXXXXXX'}),
            'bio': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'کمی درباره خودتان بنویسید...'}),
            'profile_picture': forms.FileInput(attrs={'class': 'form-control'}),
        }

import pytest
from django.urls import reverse
from django.contrib.auth import get_user_model
from accounts.factories import UserFactory
from accounts.models import User
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token
from accounts.otp_services import create_otp

User = get_user_model()

@pytest.mark.django_db
class TestUserModel:
    """تست‌های مربوط به مدل User و UserManager"""

    def test_create_user_without_email(self):
        """ساخت کاربر بدون ایمیل باید موفق باشد."""
        user = User.objects.create_user(
            username="testuser",
            email=None,
            password="TestPass123!"
        )

        assert user.pk is not None
        assert user.email is None
        assert user.check_password("TestPass123!")


    def test_multiple_users_without_email(self):
        """چند کاربر می‌توانند بدون ایمیل ثبت‌نام کنند."""
        user1 = User.objects.create_user(
            username="user1",
            password="TestPass123!"
        )
        user2 = User.objects.create_user(
            username="user2",
            password="TestPass123!"
        )

        assert user1.email is None
        assert user2.email is None
        assert user1.pk != user2.pk
    def test_create_superuser(self):
        """تست ساخت سوپر یوزر"""
        admin = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="adminpassword"
        )
        assert admin.is_superuser is True
        assert admin.is_verified is True
        assert admin.is_staff is True
        assert admin.email == "admin@example.com"

    def test_user_str_representation(self):
        """تست رشته نمایش مدل"""
        user = UserFactory(username="kosar", email="kosar@test.com")
        assert str(user) == "kosar (kosar@test.com)"



@pytest.mark.django_db
class TestAccountViews:
    """تست‌های مربوط به ویوها و جریان‌های کاربر"""

    @pytest.fixture
    def user(self):
        user = UserFactory()
        user.set_password('securepassword123')
        user.save()
        return user

    def test_register_view_get(self, client):
        """تست نمایش فرم ثبت‌نام"""
        url = reverse('accounts:register')
        response = client.get(url)

        assert response.status_code == 200
        assert 'form' in response.context

    def test_register_view_post_success(self, client, monkeypatch):
        """تست ثبت‌نام موفق و انتقال به مرحله تأیید موبایل"""

        monkeypatch.setattr(
            "accounts.otp_services.send_otp",
            lambda phone_number, code: True,
        )
        url = reverse('accounts:register')

        data = {
            'username': 'newuser',
            'email': 'test@example.com',
            'first_name': 'Test',
            'last_name': 'User',
            'phone_number': '09120000000',
            'bio': 'Test bio',
            'password1': 'TestPass123!',
            'password2': 'TestPass123!',
        }

        response = client.post(url, data)
        user = User.objects.get(username='newuser')

        assert response.status_code == 302
        assert response.url == reverse('accounts:verify_phone')
        assert user.is_verified is False
        assert client.session['pending_verification_user_id'] == user.id
        assert hasattr(user, 'phone_verification')

    
    def test_verify_phone_view_get(self, client):
        """صفحه تأیید موبایل برای کاربر ثبت‌نام‌شده نمایش داده شود."""

        user = UserFactory(is_verified=False)
        create_otp(user)

        session = client.session
        session['pending_verification_user_id'] = user.id
        session.save()

        response = client.get(reverse('accounts:verify_phone'))

        assert response.status_code == 200
        assert response.context['phone_number'] == user.phone_number

    def test_verify_phone_view_success(self, client):
        """کد صحیح باید شماره را تأیید و کاربر را وارد حساب کند."""

        user = UserFactory(is_verified=False)
        code = create_otp(user)

        session = client.session
        session['pending_verification_user_id'] = user.id
        session.save()

        response = client.post(
            reverse('accounts:verify_phone'),
            {'code': code},
        )

        user.refresh_from_db()

        assert response.status_code == 302
        assert response.url == reverse('shop:home')
        assert user.is_verified is True
        assert '_auth_user_id' in client.session
        assert 'pending_verification_user_id' not in client.session

    def test_verify_phone_view_wrong_code(self, client):
        """کد اشتباه نباید شماره را تأیید کند."""

        user = UserFactory(is_verified=False)
        create_otp(user)

        session = client.session
        session['pending_verification_user_id'] = user.id
        session.save()

        response = client.post(
            reverse('accounts:verify_phone'),
            {'code': '000000'},
        )

        user.refresh_from_db()

        assert response.status_code == 200
        assert user.is_verified is False
        assert '_auth_user_id' not in client.session


    def test_profile_view_requires_login(self, client):
        """پروفایل فقط برای کاربران واردشده قابل دسترسی است"""

        response = client.get(reverse('accounts:profile'))

        assert response.status_code == 302

    def test_profile_view_authenticated(self, client):
        """کاربر واردشده می‌تواند پروفایل را ببیند"""

        user = UserFactory()
        client.force_login(user)

        response = client.get(reverse('accounts:profile'))

        assert response.status_code == 200

    def test_logout_view(self, client, user):
        """تست خروج از سیستم"""

        client.login(
            username=user.username,
            password='securepassword123',
        )

        response = client.post(reverse('accounts:logout'))

        assert response.status_code == 302
        assert '_auth_user_id' not in client.session

    def test_profile_edit_view_post(self, client):
        """تست ویرایش پروفایل"""

        user = UserFactory()
        client.force_login(user)

        data = {
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'phone_number': user.phone_number,
            'bio': 'New bio content',
            'birth_date': '1990-01-01',
        }

        response = client.post(
            reverse('accounts:profile_edit'),
            data=data,
        )

        assert response.status_code in [200, 302]

        user.refresh_from_db()

        assert user.bio == 'New bio content'


    
    def test_verify_phone_without_session(self, client):
        """بدون Session معتبر، صفحه تأیید در دسترس نباشد."""

        response = client.get(reverse('accounts:verify_phone'))

        assert response.status_code == 302
        assert response.url == reverse('accounts:register')

    def test_verify_phone_inactive_user(self, client):
        """کاربر غیرفعال نباید بتواند شماره خود را تأیید کند."""

        user = UserFactory(is_verified=False, is_active=False)

        session = client.session
        session['pending_verification_user_id'] = user.id
        session.save()

        response = client.get(reverse('accounts:verify_phone'))

        assert response.status_code == 302
        assert response.url == reverse('accounts:register')
        assert 'pending_verification_user_id' not in client.session



@pytest.mark.django_db
class TestVerifiedAPI:

    def test_unverified_user_cannot_get_token(self):
        user = UserFactory(is_verified=False)
        user.set_password("securepassword123")
        user.save()

        client = APIClient()

        response = client.post(
            reverse("accounts:api_token"),
            {
                "username": user.username,
                "password": "securepassword123",
            },
            format="json",
        )

        assert response.status_code == 400
        assert not Token.objects.filter(user=user).exists()

    def test_unverified_user_cannot_access_profile_with_token(self):
        user = UserFactory(is_verified=False)
        token = Token.objects.create(user=user)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = client.get(reverse("accounts:api_profile"))

        assert response.status_code == 403
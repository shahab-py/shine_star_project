
import pytest

from datetime import timedelta
from django.utils import timezone

from accounts.factories import UserFactory
from accounts.models import PhoneVerification
from accounts.otp_services import (
    create_otp,
    verify_otp,
    OTP_MAX_ATTEMPTS,
    OTP_EXPIRY_MINUTES,
    OTP_RESEND_SECONDS,
)
from django.urls import reverse
from accounts.otp_services import issue_otp

@pytest.mark.django_db
def test_create_otp():
    user = UserFactory()

    code = create_otp(user)

    verification = PhoneVerification.objects.get(user=user)

    assert len(code) == 6
    assert code.isdigit()
    assert verification.code_hash != code
    assert verification.last_sent_at is not None
    assert verification.consumed_at is None


@pytest.mark.django_db
def test_verify_correct_otp():
    user = UserFactory()
    code = create_otp(user)

    assert verify_otp(user, code) is True

    verification = PhoneVerification.objects.get(user=user)
    assert verification.consumed_at is not None


@pytest.mark.django_db
def test_otp_cannot_be_used_twice():
    user = UserFactory()
    code = create_otp(user)

    assert verify_otp(user, code) is True
    assert verify_otp(user, code) is False


@pytest.mark.django_db
def test_wrong_otp_increases_attempts():
    user = UserFactory()
    create_otp(user)

    assert verify_otp(user, "000000") is False

    verification = PhoneVerification.objects.get(user=user)
    assert verification.attempts == 1


@pytest.mark.django_db
def test_otp_expires():
    user = UserFactory()
    code = create_otp(user)

    verification = PhoneVerification.objects.get(user=user)
    verification.expires_at = timezone.now() - timedelta(seconds=1)
    verification.save(update_fields=["expires_at"])

    assert verify_otp(user, code) is False


@pytest.mark.django_db
def test_otp_max_attempts():
    user = UserFactory()
    create_otp(user)

    verification = PhoneVerification.objects.get(user=user)
    verification.attempts = OTP_MAX_ATTEMPTS
    verification.save(update_fields=["attempts"])

    assert verify_otp(user, "000000") is False


@pytest.mark.django_db
def test_resend_otp_cooldown():
    user = UserFactory()

    create_otp(user)

    with pytest.raises(ValueError):
        create_otp(user)


@pytest.mark.django_db
def test_resend_otp_after_cooldown():
    user = UserFactory()
    first_code = create_otp(user)

    verification = PhoneVerification.objects.get(user=user)
    verification.last_sent_at = (
        timezone.now() - timedelta(seconds=OTP_RESEND_SECONDS + 1)
    )
    verification.save(update_fields=["last_sent_at"])

    second_code = create_otp(user)

    assert first_code != second_code

    verification.refresh_from_db()
    assert verification.code_hash is not None
    assert verification.attempts == 0


@pytest.mark.django_db
def test_issue_otp_preserves_previous_code_on_send_failure(monkeypatch):
    from accounts import otp_services

    user = UserFactory()
    old_code = create_otp(user)

    verification = PhoneVerification.objects.get(user=user)
    old_hash = verification.code_hash
    old_expiry = verification.expires_at
    old_sent_at = verification.last_sent_at
    old_attempts = verification.attempts
    old_consumed_at = verification.consumed_at

    verification.last_sent_at = (
        timezone.now() - timedelta(seconds=OTP_RESEND_SECONDS + 1)
    )
    verification.save(update_fields=["last_sent_at"])
    verification.refresh_from_db()
    old_sent_at = verification.last_sent_at

    def failed_send(phone_number, code):
        raise RuntimeError("SMS service unavailable")

    monkeypatch.setattr(otp_services, "send_otp", failed_send)

    with pytest.raises(RuntimeError):
        issue_otp(user)

    verification.refresh_from_db()

    assert verification.code_hash == old_hash
    assert verification.expires_at == old_expiry
    assert verification.last_sent_at == old_sent_at
    assert verification.attempts == old_attempts
    assert verification.consumed_at == old_consumed_at
    assert verify_otp(user, old_code) is True


@pytest.mark.django_db
def test_resend_otp_view_success(client, monkeypatch):
    from accounts import otp_services

    user = UserFactory(is_verified=False)
    first_code = create_otp(user)

    verification = PhoneVerification.objects.get(user=user)
    verification.last_sent_at = (
        timezone.now() - timedelta(seconds=OTP_RESEND_SECONDS + 1)
    )
    verification.save(update_fields=["last_sent_at"])

    sent_codes = []

    def fake_send(phone_number, code):
        sent_codes.append(code)
        return True

    monkeypatch.setattr(otp_services, "send_otp", fake_send)

    session = client.session
    session["pending_verification_user_id"] = user.id
    session.save()

    response = client.post(reverse("accounts:resend_otp"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:verify_phone")
    assert len(sent_codes) == 1
    assert sent_codes[0] != first_code

    verification.refresh_from_db()
    assert verification.code_hash != otp_services.hash_otp(first_code)
    assert verify_otp(user, sent_codes[0]) is True


@pytest.mark.django_db
def test_resend_otp_view_cooldown(client, monkeypatch):
    from accounts import otp_services

    user = UserFactory(is_verified=False)
    create_otp(user)

    def fake_send(phone_number, code):
        pytest.fail("SMS must not be sent during cooldown")

    monkeypatch.setattr(otp_services, "send_otp", fake_send)

    session = client.session
    session["pending_verification_user_id"] = user.id
    session.save()

    response = client.post(reverse("accounts:resend_otp"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:verify_phone")


@pytest.mark.django_db
def test_resend_otp_without_session(client):
    response = client.post(reverse("accounts:resend_otp"))

    assert response.status_code == 302
    assert response.url == reverse("accounts:register")


@pytest.mark.django_db
def test_resend_otp_rejects_get(client):
    response = client.get(reverse("accounts:resend_otp"))

    assert response.status_code == 405

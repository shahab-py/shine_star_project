
import hashlib
import hmac
import secrets
import logging

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import PhoneVerification

logger = logging.getLogger(__name__)

OTP_LENGTH = 6
OTP_EXPIRY_MINUTES = 2
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60


def generate_otp():
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def hash_otp(code):
    key = settings.SECRET_KEY.encode("utf-8")

    return hmac.new(
        key,
        code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _get_locked_verification(user):
    now = timezone.now()

    verification, created = (
        PhoneVerification.objects.select_for_update().get_or_create(
            user=user,
            defaults={
                "code_hash": "",
                "expires_at": now,
            },
        )
    )

    return verification, created


def _check_resend_cooldown(verification, created, now):
    if created or not verification.last_sent_at:
        return

    resend_available_at = (
        verification.last_sent_at
        + timedelta(seconds=OTP_RESEND_SECONDS)
    )

    if now < resend_available_at:
        remaining = int(
            (resend_available_at - now).total_seconds()
        ) + 1

        raise ValueError(
            f"برای ارسال مجدد کد، {remaining} ثانیه صبر کنید."
        )


def _save_new_otp(verification, code, now):
    verification.code_hash = hash_otp(code)
    verification.expires_at = (
        now + timedelta(minutes=OTP_EXPIRY_MINUTES)
    )
    verification.attempts = 0
    verification.last_sent_at = now
    verification.consumed_at = None

    verification.save()


def create_otp(user):
    """
    ساخت و ذخیره OTP بدون ارسال پیامک.
    """

    now = timezone.now()

    with transaction.atomic():
        verification, created = _get_locked_verification(user)

        _check_resend_cooldown(verification, created, now)

        code = generate_otp()
        _save_new_otp(verification, code, now)

    return code


def issue_otp(user):
    """
    ارسال OTP و ذخیره آن فقط پس از موفقیت ارسال.
    """

    now = timezone.now()

    with transaction.atomic():
        verification, created = _get_locked_verification(user)

        _check_resend_cooldown(verification, created, now)

        code = generate_otp()

        send_otp(user.phone_number, code)

        _save_new_otp(verification, code, now)

    return code


def verify_otp(user, code):
    if not isinstance(code, str):
        return False

    if len(code) != OTP_LENGTH or not code.isdigit():
        return False

    with transaction.atomic():
        try:
            verification = (
                PhoneVerification.objects.select_for_update().get(
                    user=user
                )
            )
        except PhoneVerification.DoesNotExist:
            return False

        now = timezone.now()

        if verification.consumed_at is not None:
            return False

        if now >= verification.expires_at:
            return False

        if verification.attempts >= OTP_MAX_ATTEMPTS:
            return False

        if not hmac.compare_digest(
            verification.code_hash,
            hash_otp(code),
        ):
            verification.attempts += 1
            verification.save(update_fields=["attempts"])
            return False

        verification.consumed_at = now
        verification.save(update_fields=["consumed_at"])

        return True


def send_otp(phone_number, code):
    """
    ارسال کد تأیید.
    در محیط توسعه فقط در ترمینال ثبت می‌شود.
    """

    if settings.DEBUG:
        logger.warning(
            "Development OTP | Phone: %s | Code: %s",
            phone_number,
            code,
        )
        return True

    raise RuntimeError(
        "سرویس ارسال پیامک هنوز پیکربندی نشده است."
    )

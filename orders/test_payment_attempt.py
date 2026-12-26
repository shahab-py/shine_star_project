
import pytest
from django.db import IntegrityError, transaction

from orders.factories import OrderFactory
from orders.models import PaymentAttempt


@pytest.mark.django_db
def test_create_payment_attempt():
    order = OrderFactory()

    attempt = PaymentAttempt.objects.create(
        order=order,
        authority="authority_test_001",
        amount=100000,
    )

    assert attempt.order == order
    assert attempt.gateway_status == "pending"
    assert attempt.processing_status == "pending"
    assert attempt.ref_id == ""


@pytest.mark.django_db
def test_order_can_have_multiple_payment_attempts():
    order = OrderFactory()

    first_attempt = PaymentAttempt.objects.create(
        order=order,
        authority="authority_test_002",
        amount=100000,
    )

    second_attempt = PaymentAttempt.objects.create(
        order=order,
        authority="authority_test_003",
        amount=100000,
    )

    assert order.payment_attempts.count() == 2
    assert first_attempt.pk != second_attempt.pk



@pytest.mark.django_db
def test_multiple_payment_attempts_can_have_empty_authority():
    order = OrderFactory()

    first_attempt = PaymentAttempt.objects.create(
        order=order,
        amount=100000,
    )

    second_attempt = PaymentAttempt.objects.create(
        order=order,
        amount=100000,
    )

    assert first_attempt.authority == ""
    assert second_attempt.authority == ""
    assert order.payment_attempts.count() == 2


@pytest.mark.django_db
def test_payment_attempt_authority_must_be_unique():
    order = OrderFactory()

    PaymentAttempt.objects.create(
        order=order,
        authority="duplicate_authority",
        amount=100000,
    )

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            PaymentAttempt.objects.create(
                order=order,
                authority="duplicate_authority",
                amount=200000,
            )

@pytest.mark.django_db
def test_order_with_payment_attempt_cannot_be_deleted():
    from django.db.models.deletion import ProtectedError

    order = OrderFactory()

    PaymentAttempt.objects.create(
        order=order,
        authority="protected_authority_001",
        amount=100000,
    )

    with pytest.raises(ProtectedError):
        order.delete()
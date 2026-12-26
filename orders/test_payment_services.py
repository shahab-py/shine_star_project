
import pytest
from decimal import Decimal
from django.utils import timezone
from orders.models import PaymentAttempt
from orders.services import create_payment_attempt
from django.core.exceptions import ValidationError
from orders.factories import OrderFactory, OrderItemFactory
from shop.factories import ProductFactory
from orders.services import (
    save_payment_authority,
    record_gateway_verification,
    finalize_payment_attempt,
)


@pytest.mark.django_db
def test_create_payment_attempt():
    order = OrderFactory(
        total_price=Decimal("100000"),
    )

    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    order.refresh_from_db()

    assert attempt.order_id == order.id
    assert attempt.amount == Decimal("100000")
    assert attempt.gateway_status == "pending"
    assert attempt.processing_status == "pending"
    assert order.payment_request_started_at == reservation_time



@pytest.mark.django_db
def test_create_payment_attempt_rejects_duplicate_request():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    first_attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    with pytest.raises(ValidationError):
        create_payment_attempt(
            order_id=order.id,
            reservation_time=timezone.now(),
        )

    assert PaymentAttempt.objects.filter(order=order).count() == 1

    order.refresh_from_db()
    assert order.payment_request_started_at == reservation_time


from orders.services import save_payment_authority


@pytest.mark.django_db
def test_save_payment_authority():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    updated_attempt = save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    order.refresh_from_db()
    updated_attempt.refresh_from_db()

    assert updated_attempt.authority == authority
    assert order.payment_authority == authority
    assert order.payment_request_started_at is None


@pytest.mark.django_db
def test_save_payment_authority_rejects_duplicate_authority():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    with pytest.raises(ValidationError):
        save_payment_authority(
            attempt_id=attempt.id,
            authority="A00000000000000000000000000000654321",
            reservation_time=reservation_time,
        )

    attempt.refresh_from_db()
    order.refresh_from_db()

    assert attempt.authority == authority
    assert order.payment_authority == authority

from orders.services import record_gateway_verification


@pytest.mark.django_db
def test_record_gateway_verification():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"
    ref_id = "123456789"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    updated_attempt = record_gateway_verification(
        order_id=order.id,
        authority=authority,
        ref_id=ref_id,
    )

    updated_attempt.refresh_from_db()

    assert updated_attempt.gateway_status == "verified"
    assert updated_attempt.ref_id == ref_id
    assert updated_attempt.verified_at is not None
    assert updated_attempt.processing_status == "pending"        

@pytest.mark.django_db
def test_record_gateway_verification_rejects_different_ref_id():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    record_gateway_verification(
        order_id=order.id,
        authority=authority,
        ref_id="123456789",
    )

    with pytest.raises(ValidationError):
        record_gateway_verification(
            order_id=order.id,
            authority=authority,
            ref_id="987654321",
        )

    attempt.refresh_from_db()

    assert attempt.gateway_status == "verified"
    assert attempt.ref_id == "123456789"    

@pytest.mark.django_db
def test_record_gateway_verification_rejects_rejected_attempt():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    attempt.gateway_status = "rejected"
    attempt.save(update_fields=["gateway_status"])

    with pytest.raises(ValidationError):
        record_gateway_verification(
            order_id=order.id,
            authority=authority,
            ref_id="123456789",
        )

    attempt.refresh_from_db()
    assert attempt.gateway_status == "rejected"
    assert attempt.ref_id == ""


@pytest.mark.django_db
def test_record_gateway_verification_rejects_empty_ref_id():
    order = OrderFactory(total_price=Decimal("100000"))
    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    with pytest.raises(ValidationError):
        record_gateway_verification(
            order_id=order.id,
            authority=authority,
            ref_id="   ",
        )

    attempt.refresh_from_db()
    assert attempt.gateway_status == "pending"
    assert attempt.ref_id == ""
    assert attempt.verified_at is None


@pytest.mark.django_db
def test_finalize_payment_attempt_success():
    order = OrderFactory(total_price=Decimal("100000"))

    product = ProductFactory(stock=10)

    OrderItemFactory(
        order=order,
        product=product,
        price_at_purchase=50000,
        quantity=2,
    )

    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"
    ref_id = "123456789"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    record_gateway_verification(
        order_id=order.id,
        authority=authority,
        ref_id=ref_id,
    )

    finalized_attempt = finalize_payment_attempt(attempt.id)

    order.refresh_from_db()
    product.refresh_from_db()
    finalized_attempt.refresh_from_db()

    assert order.paid is True
    assert order.status == "paid"
    assert order.payment_ref_id == ref_id

    assert product.stock == 8

    assert finalized_attempt.gateway_status == "verified"
    assert finalized_attempt.processing_status == "completed"
    assert finalized_attempt.finalized_at is not None
    assert finalized_attempt.error_message == ""    


@pytest.mark.django_db
def test_finalize_payment_attempt_does_not_decrease_stock_twice():
    order = OrderFactory(total_price=Decimal("100000"))
    product = ProductFactory(stock=10)

    OrderItemFactory(
        order=order,
        product=product,
        price_at_purchase=50000,
        quantity=2,
    )

    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    record_gateway_verification(
        order_id=order.id,
        authority=authority,
        ref_id="123456789",
    )

    finalize_payment_attempt(attempt.id)
    finalize_payment_attempt(attempt.id)

    product.refresh_from_db()
    order.refresh_from_db()

    assert product.stock == 8
    assert order.paid is True
    assert order.status == "paid"    


@pytest.mark.django_db
def test_finalize_payment_attempt_with_insufficient_stock():
    order = OrderFactory(total_price=Decimal("150000"))
    product = ProductFactory(stock=1)

    OrderItemFactory(
        order=order,
        product=product,
        price_at_purchase=50000,
        quantity=3,
    )

    reservation_time = timezone.now()

    attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    authority = "A00000000000000000000000000000123456"

    save_payment_authority(
        attempt_id=attempt.id,
        authority=authority,
        reservation_time=reservation_time,
    )

    record_gateway_verification(
        order_id=order.id,
        authority=authority,
        ref_id="123456789",
    )

    finalized_attempt = finalize_payment_attempt(attempt.id)

    order.refresh_from_db()
    product.refresh_from_db()
    finalized_attempt.refresh_from_db()

    assert order.paid is True
    assert order.status == "payment_review"
    assert order.payment_ref_id == "123456789"

    assert product.stock == 1

    assert finalized_attempt.processing_status == "review"
    assert finalized_attempt.error_message    


@pytest.mark.django_db
def test_finalize_second_verified_attempt_requires_review():
    order = OrderFactory(total_price=Decimal("50000"))
    product = ProductFactory(stock=10)

    OrderItemFactory(
        order=order,
        product=product,
        price_at_purchase=50000,
        quantity=1,
    )

    reservation_time = timezone.now()

    first_attempt = create_payment_attempt(
        order_id=order.id,
        reservation_time=reservation_time,
    )

    first_authority = "FIRST_AUTHORITY_123456"

    save_payment_authority(
        attempt_id=first_attempt.id,
        authority=first_authority,
        reservation_time=reservation_time,
    )

    record_gateway_verification(
        order_id=order.id,
        authority=first_authority,
        ref_id="111111",
    )

    finalize_payment_attempt(first_attempt.id)

    second_attempt = PaymentAttempt.objects.create(
        order=order,
        authority="SECOND_AUTHORITY_123456",
        amount=order.total_price,
        gateway_status="verified",
        ref_id="222222",
        verified_at=timezone.now(),
    )

    finalize_payment_attempt(second_attempt.id)

    order.refresh_from_db()
    product.refresh_from_db()
    second_attempt.refresh_from_db()

    assert order.paid is True
    assert order.payment_ref_id == "111111"
    assert product.stock == 9

    assert second_attempt.gateway_status == "verified"
    assert second_attempt.processing_status == "review"
    assert second_attempt.error_message    


@pytest.mark.django_db
def test_finalize_payment_attempt_for_cancelled_order():
    order = OrderFactory(
        total_price=Decimal("50000"),
        status="cancelled",
        paid=False,
        payment_authority="CANCELLED_AUTHORITY",
    )

    product = ProductFactory(stock=10)

    OrderItemFactory(
        order=order,
        product=product,
        price_at_purchase=50000,
        quantity=1,
    )

    attempt = PaymentAttempt.objects.create(
        order=order,
        authority="CANCELLED_AUTHORITY",
        amount=order.total_price,
        gateway_status="verified",
        ref_id="333333",
        verified_at=timezone.now(),
    )

    finalize_payment_attempt(attempt.id)

    order.refresh_from_db()
    attempt.refresh_from_db()

    assert order.paid is False
    assert order.status == "cancelled"
    assert order.payment_ref_id == ""

    assert attempt.gateway_status == "verified"
    assert attempt.processing_status == "review"
    assert attempt.finalized_at is not None
    assert attempt.error_message    
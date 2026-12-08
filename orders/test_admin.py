
import pytest
from django.urls import reverse

from .factories import OrderFactory, UserFactory


pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in_admin(admin_client):
    admin_user = UserFactory(
        is_staff=True,
        is_superuser=True,
    )
    admin_client.force_login(admin_user)
    return admin_client


def run_admin_action(client, action_name, order):
    url = reverse("admin:orders_order_changelist")

    return client.post(
        url,
        {
            "action": action_name,
            "_selected_action": [str(order.pk)],
        },
    )


def test_mark_processing_changes_paid_order_status(logged_in_admin):
    order = OrderFactory(
        paid=True,
        status="paid",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_processing",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "processing"
    assert order.paid is True


def test_mark_shipped_requires_tracking_code(logged_in_admin):
    order = OrderFactory(
        paid=True,
        status="processing",
        shipping_tracking_code="",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_shipped",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "processing"
    assert order.shipped_at is None


def test_mark_shipped_updates_status_and_timestamp(logged_in_admin):
    order = OrderFactory(
        paid=True,
        status="processing",
        shipping_tracking_code="123456789",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_shipped",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "shipped"
    assert order.shipped_at is not None


def test_mark_delivered_updates_status_and_timestamp(logged_in_admin):
    order = OrderFactory(
        paid=True,
        status="shipped",
        shipping_tracking_code="123456789",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_delivered",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "delivered"
    assert order.delivered_at is not None


def test_unpaid_order_cannot_be_shipped(logged_in_admin):
    order = OrderFactory(
        paid=False,
        status="processing",
        shipping_tracking_code="123456789",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_shipped",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "processing"
    assert order.shipped_at is None


def test_admin_cannot_skip_processing_step(logged_in_admin):
    order = OrderFactory(
        paid=True,
        status="paid",
        shipping_tracking_code="123456789",
    )

    response = run_admin_action(
        logged_in_admin,
        "mark_shipped",
        order,
    )

    order.refresh_from_db()

    assert response.status_code == 302
    assert order.status == "paid"
    assert order.shipped_at is None

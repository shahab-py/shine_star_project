
import pytest

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse

from .factories import ProductFactory
from .models import ProductLike


User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="testuser",
        email="testuser@example.com",
        password="TestPassword123!"
    )


@pytest.fixture
def product(db):
    return ProductFactory(name="Like Test Product")


@pytest.mark.django_db
def test_authenticated_user_can_like_product(client, user, product):
    client.force_login(user)

    url = reverse("shop:product_like_toggle", args=[product.pk])
    response = client.post(url)

    assert response.status_code == 302
    assert ProductLike.objects.filter(
        product=product,
        user=user
    ).exists()


@pytest.mark.django_db
def test_user_can_unlike_product(client, user, product):
    client.force_login(user)

    ProductLike.objects.create(product=product, user=user)

    url = reverse("shop:product_like_toggle", args=[product.pk])
    response = client.post(url)

    assert response.status_code == 302
    assert not ProductLike.objects.filter(
        product=product,
        user=user
    ).exists()


@pytest.mark.django_db
def test_anonymous_user_is_redirected_to_login(client, product):
    url = reverse("shop:product_like_toggle", args=[product.pk])
    response = client.post(url)

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))
    assert not ProductLike.objects.filter(product=product).exists()


@pytest.mark.django_db
def test_like_toggle_does_not_accept_get(client, user, product):
    client.force_login(user)

    url = reverse("shop:product_like_toggle", args=[product.pk])
    response = client.get(url)

    assert response.status_code == 405
    assert not ProductLike.objects.filter(
        product=product,
        user=user
    ).exists()


@pytest.mark.django_db
def test_product_detail_displays_like_status_and_count(client, user, product):
    client.force_login(user)

    ProductLike.objects.create(product=product, user=user)

    url = reverse("shop:product_detail", args=[product.pk])
    response = client.get(url)

    assert response.status_code == 200
    assert response.context["is_liked"] is True
    assert response.context["like_count"] == 1


@pytest.mark.django_db
def test_duplicate_like_is_prevented_by_database(user, product):
    ProductLike.objects.create(product=product, user=user)

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ProductLike.objects.create(product=product, user=user)

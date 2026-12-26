from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Order, OrderItem, PaymentAttempt
from shop.models import Product
from shop.cart import Cart
from django.utils import timezone

@transaction.atomic
def create_order_from_cart(request, customer_data):
    cart = Cart(request)

    cart_items = cart.cart.copy()

    if not cart_items:
        raise ValidationError("سبد خرید خالی است.")

    try:
        product_ids = [
            int(product_id)
            for product_id in cart_items
        ]

    except (ValueError, TypeError):
        raise ValidationError(
            "شناسه یکی از محصولات سبد خرید معتبر نیست."
        )

    if any(product_id <= 0 for product_id in product_ids):
        raise ValidationError(
            "شناسه محصولات باید عددی مثبت باشد."
        )

    products = Product.objects.select_for_update().filter(
        id__in=product_ids
    )

    products_by_id = {
        product.id: product
        for product in products
    }

    if len(products_by_id) != len(product_ids):
        raise ValidationError("یکی از محصولات سبد خرید دیگر موجود نیست.")

    total_price = Decimal("0")

    validated_items = []

    for product_id, cart_item in cart_items.items():
        product = products_by_id[int(product_id)]
        if product.price <= 0:
            raise ValidationError(
                f"قیمت محصول {product.name} معتبر نیست."
            )
        try:
            quantity = int(cart_item["quantity"])

        except (ValueError, TypeError, KeyError):
            raise ValidationError(
                "تعداد یکی از محصولات سبد خرید معتبر نیست."
            )

        if quantity <= 0:
            raise ValidationError("تعداد محصول معتبر نیست.")

        if not product.is_available:
            raise ValidationError(
                f"محصول {product.name} قابل فروش نیست."
            )

        if product.stock < quantity:
            raise ValidationError(
                f"موجودی محصول {product.name} کافی نیست."
            )

        total_price += product.price * quantity

        validated_items.append({
            "product": product,
            "price": product.price,
            "quantity": quantity,
        })

    order = Order.objects.create(
        user=(
            request.user
            if request.user.is_authenticated
            else None
        ),
        first_name=customer_data["first_name"],
        last_name=customer_data["last_name"],
        email=customer_data["email"],
        address=customer_data["address"],
        city=customer_data["city"],
        postcode=customer_data["postcode"],
        phone_number=customer_data["phone_number"],
        province=customer_data.get("province"),
        status="pending",
        total_price=total_price,
    )

    for item in validated_items:
        OrderItem.objects.create(
            order=order,
            product=item["product"],
            price_at_purchase=item["price"],
            quantity=item["quantity"],
        )

    if order.user_id is None:
        guest_order_ids = request.session.get(
            "guest_order_ids",
            [],
        )

        guest_order_ids.append(order.id)

        request.session["guest_order_ids"] = guest_order_ids[-20:]

    cart.clear()

    return order

def cancel_order(order_id):
    with transaction.atomic():
        order = (
            Order.objects
            .select_for_update()
            .filter(id=order_id)
            .first()
        )

        if order is None:
            raise ValidationError("سفارش پیدا نشد.")

        if (
            order.status != "pending"
            or order.paid
            or order.payment_request_started_at is not None
            or order.payment_authority != ""
        ):
            raise ValidationError(
                "این سفارش در حال حاضر قابل لغو نیست."
            )

        order.status = "cancelled"
        order.save(update_fields=["status"])

        return order

    
def create_payment_attempt(order_id, reservation_time):
    with transaction.atomic():
        order = (
            Order.objects
            .select_for_update()
            .get(id=order_id)
        )

        if order.paid or order.status == "paid":
            raise ValidationError("این سفارش قبلاً پرداخت شده است.")

        if (
            order.status != "pending"
            or order.expires_at <= reservation_time
        ):
            raise ValidationError(
                "سفارش برای شروع پرداخت معتبر نیست."
            )

        if (
            order.payment_authority
            or order.payment_request_started_at is not None
        ):
            raise ValidationError(
                "برای این سفارش درخواست پرداخت دیگری در جریان است."
            )

        if order.total_price <= 0:
            raise ValidationError("مبلغ سفارش معتبر نیست.")

        attempt = PaymentAttempt.objects.create(
            order=order,
            amount=order.total_price,
        )

        order.payment_request_started_at = reservation_time
        order.save(update_fields=["payment_request_started_at"])

        return attempt



def save_payment_authority(
    attempt_id,
    authority,
    reservation_time,
):
    with transaction.atomic():
        attempt = (
            PaymentAttempt.objects
            .select_for_update()
            .select_related("order")
            .get(id=attempt_id)
        )

        order = (
            Order.objects
            .select_for_update()
            .get(id=attempt.order_id)
        )

        if (
            order.payment_request_started_at != reservation_time
            or order.status != "pending"
            or order.expires_at <= timezone.now()
            or order.paid
        ):
            raise ValidationError(
                "وضعیت سفارش برای ثبت شناسه پرداخت معتبر نیست."
            )

        if attempt.authority:
            raise ValidationError(
                "شناسه پرداخت این تلاش قبلاً ثبت شده است."
            )

        attempt.authority = authority
        attempt.save(update_fields=["authority"])

        order.payment_authority = authority
        order.payment_request_started_at = None
        order.save(
            update_fields=[
                "payment_authority",
                "payment_request_started_at",
            ]
        )

        return attempt



def record_gateway_verification(order_id, authority, ref_id):
    ref_id = str(ref_id or "").strip()

    if not ref_id:
        raise ValidationError(
            "شناسه پیگیری پرداخت معتبر نیست."
        )
    with transaction.atomic():
        attempt = (
            PaymentAttempt.objects
            .select_for_update()
            .filter(
                order_id=order_id,
                authority=authority,
            )
            .first()
        )

        if attempt is None:
            raise ValidationError(
                "تلاش پرداخت معتبر پیدا نشد."
            )

        if attempt.gateway_status == "rejected":
            raise ValidationError(
                "این تلاش پرداخت قبلاً رد شده است."
            )

        if attempt.gateway_status == "verified":
            if attempt.ref_id != str(ref_id):
                raise ValidationError(
                    "شناسه پیگیری با تأیید قبلی مطابقت ندارد."
                )
            return attempt

        attempt.gateway_status = "verified"
        attempt.ref_id = str(ref_id).strip()
        attempt.verified_at = timezone.now()

        attempt.save(
            update_fields=[
                "gateway_status",
                "ref_id",
                "verified_at",
            ]
        )

        return attempt




def finalize_payment_attempt(attempt_id):
    with transaction.atomic():
        attempt = (
            PaymentAttempt.objects
            .select_for_update()
            .get(id=attempt_id)
        )

        if attempt.gateway_status != "verified":
            raise ValidationError(
                "درگاه پرداخت را تأیید نکرده است."
            )

        if attempt.processing_status in ("completed", "review"):
            return attempt

        order = (
            Order.objects
            .select_for_update()
            .get(id=attempt.order_id)
        )

        # جلوگیری از نهایی‌سازی مجدد سفارش پرداخت‌شده
        if order.paid:
            attempt.processing_status = "review"
            attempt.finalized_at = timezone.now()
            attempt.error_message = (
                "سفارش قبلاً پرداخت شده است؛ "
                "این تلاش نیازمند بررسی مغایرت مالی است."
            )
            attempt.save(
                update_fields=[
                    "processing_status",
                    "finalized_at",
                    "error_message",
                ]
            )
            return attempt

        # فقط سفارش‌های pending و expired قابل پرداخت هستند
        if order.status not in ("pending", "expired"):
            attempt.processing_status = "review"
            attempt.finalized_at = timezone.now()
            attempt.error_message = (
                f"وضعیت سفارش ({order.status}) اجازه نهایی‌سازی "
                "پرداخت را نمی‌دهد. نیازمند بررسی دستی است."
            )
            attempt.save(
                update_fields=[
                    "processing_status",
                    "finalized_at",
                    "error_message",
                ]
            )
            return attempt

        if order.payment_authority != attempt.authority:
            raise ValidationError(
                "شناسه پرداخت با سفارش مطابقت ندارد."
            )

        if order.total_price != attempt.amount:
            raise ValidationError(
                "مبلغ سفارش با مبلغ تلاش پرداخت مطابقت ندارد."
            )

        items = list(
            order.items.all().order_by("product_id")
        )

        if not items:
            raise ValidationError(
                "سفارش فاقد اقلام قابل پرداخت است."
            )

        product_ids = sorted({
            item.product_id for item in items
        })

        locked_products = {
            product.id: product
            for product in Product.objects
            .select_for_update()
            .filter(id__in=product_ids)
            .order_by("id")
        }

        insufficient_stock = []

        for item in items:
            product = locked_products.get(item.product_id)

            if product is None:
                insufficient_stock.append(
                    f"محصول حذف‌شده با شناسه {item.product_id}"
                )
                continue

            if product.stock < item.quantity:
                insufficient_stock.append(product.name)

        order.paid = True
        order.payment_ref_id = attempt.ref_id

        if insufficient_stock:
            order.status = "payment_review"
            attempt.processing_status = "review"
            attempt.finalized_at = timezone.now()
            attempt.error_message = (
                "موجودی کافی نیست: "
                + ", ".join(insufficient_stock)
            )

        else:
            for item in items:
                locked_products[item.product_id].decrease_stock(
                    item.quantity
                )

            order.status = "paid"
            attempt.processing_status = "completed"
            attempt.finalized_at = timezone.now()
            attempt.error_message = ""

        order.save(
            update_fields=[
                "paid",
                "status",
                "payment_ref_id",
            ]
        )

        attempt.save(
            update_fields=[
                "processing_status",
                "finalized_at",
                "error_message",
            ]
        )

        return attempt

import logging
import requests
from .services import (
    cancel_order,
    create_payment_attempt,
    save_payment_authority,
)
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.db import transaction
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views import View
from django.http import HttpResponseRedirect
from .models import Order, OrderItem, PaymentAttempt
from shop.models import Product
from django.conf import settings
from django.utils import timezone
from .access import get_accessible_order
from django.contrib.auth.decorators import login_required


logger = logging.getLogger(__name__)

def payment_start(request, order_id):
    if (
        not settings.ZARINPAL["MERCHANT_ID"]
        or not settings.ZARINPAL["START_URL"]
        or not settings.ZARINPAL.get("PAY_URL")
    ):
        logger.error("ZarinPal settings are incomplete.")
        messages.error(
            request,
            "درگاه پرداخت در حال حاضر در دسترس نیست.",
        )
        return redirect("shop:product_list")

    reservation_time = timezone.now()

    accessible_order = get_accessible_order(request, order_id)

    try:
        attempt = create_payment_attempt(
            order_id=accessible_order.id,
            reservation_time=reservation_time,
        )

    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("shop:product_list")

    order = attempt.order

    order_data = {
        "id": order.id,
        "amount": int(attempt.amount),
        "phone_number": order.phone_number,
        "email": order.email,
    }

    callback_url = request.build_absolute_uri(
        reverse(
            "orders:payment_verify",
            kwargs={"order_id": order_data["id"]},
        )
    )

    payload = {
        "merchant_id": settings.ZARINPAL["MERCHANT_ID"],
        "amount": order_data["amount"],
        "currency": "IRT",
        "callback_url": callback_url,
        "description": f"Payment for order #{order_data['id']}",
        "metadata": {
            "mobile": order_data["phone_number"],
            "email": order_data["email"],
        },
    }

    # ارتباط با درگاه خارج از تراکنش دیتابیس
    try:
        response = requests.post(
            settings.ZARINPAL["START_URL"],
            json=payload,
            timeout=15,
        )

        if not response.ok:
            logger.error(
                "ZarinPal response: status=%s body=%s",
                response.status_code,
                response.text[:1000],
            )
            response.raise_for_status()

        result = response.json()

    except (requests.RequestException, ValueError):
        logger.exception(
            "ZarinPal payment request failed for order %s",
            order_data["id"],
        )
        messages.error(
            request,
            "وضعیت درخواست پرداخت مشخص نیست. "
            "لطفاً درخواست پرداخت جدید ایجاد نکنید.",
        )
        return redirect("shop:product_list")

    if not isinstance(result, dict):
        logger.error(
            "Unexpected ZarinPal response type for order %s: %s",
            order_data["id"],
            type(result).__name__,
        )
        messages.error(
            request,
            "پاسخ درگاه قابل تشخیص نیست. "
            "وضعیت درخواست نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    data = result.get("data")

    if not isinstance(data, dict):
        logger.error(
            "Invalid ZarinPal response structure for order %s",
            order_data["id"],
        )
        messages.error(
            request,
            "پاسخ درگاه قابل تشخیص نیست. "
            "وضعیت درخواست نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    code = data.get("code")
    authority = data.get("authority")

    if isinstance(authority, str):
        authority = authority.strip()
    else:
        authority = None

    if code == 100 and not authority:
        logger.error(
            "ZarinPal returned success code without authority "
            "for order %s",
            order_data["id"],
        )
        messages.error(
            request,
            "پاسخ درگاه ناقص است. وضعیت درخواست نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    # بررسی رد صریح درخواست توسط درگاه
    if code != 100:
        errors = result.get("errors")

        explicit_rejection = (
            isinstance(errors, dict)
            and errors.get("code") is not None
            and isinstance(errors.get("message"), str)
            and bool(errors["message"].strip())
        )

        if not explicit_rejection:
            logger.error(
                "Ambiguous ZarinPal response for order %s: %s",
                order_data["id"],
                result,
            )
            messages.error(
                request,
                "وضعیت درخواست پرداخت مشخص نیست. "
                "درخواست جدید ایجاد نکنید.",
            )
            return redirect("shop:product_list")

        # رد صریح: تلاش پرداخت رد می‌شود و رزرو آزاد می‌شود.
        with transaction.atomic():
            locked_attempt = (
                PaymentAttempt.objects
                .select_for_update()
                .get(id=attempt.id)
            )

            locked_order = (
                Order.objects
                .select_for_update()
                .get(id=order_data["id"])
            )

            locked_attempt.gateway_status = "rejected"
            locked_attempt.error_message = (
                str(errors.get("message"))[:500]
            )
            locked_attempt.save(
                update_fields=[
                    "gateway_status",
                    "error_message",
                ]
            )

            if (
                locked_order.payment_request_started_at
                == reservation_time
            ):
                locked_order.payment_request_started_at = None
                locked_order.save(
                    update_fields=["payment_request_started_at"]
                )

        logger.warning(
            "ZarinPal explicitly rejected payment request "
            "for order %s: %s",
            order_data["id"],
            errors,
        )

        messages.error(
            request,
            "درخواست پرداخت از طرف درگاه پذیرفته نشد.",
        )
        return redirect("shop:product_list")

    # ذخیره Authority از طریق سرویس پرداخت
    try:
        save_payment_authority(
            attempt_id=attempt.id,
            authority=authority,
            reservation_time=reservation_time,
        )

    except ValidationError as exc:
        logger.exception(
            "Could not save payment authority for order %s",
            order_data["id"],
        )
        messages.error(
            request,
            "ذخیره اطلاعات پرداخت انجام نشد. "
            "سفارش نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    except Exception:
        logger.exception(
            "Unexpected error while saving payment authority "
            "for order %s",
            order_data["id"],
        )
        messages.error(
            request,
            "خطای غیرمنتظره در ثبت اطلاعات پرداخت رخ داد. "
            "سفارش نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    return redirect(
        f"{settings.ZARINPAL['PAY_URL'].rstrip('/')}/{authority}"
    )

def payment_verify(request, order_id):
    authority = request.GET.get("Authority", "").strip()
    status = request.GET.get("Status", "").strip()

    if not authority or status != "OK":
        messages.error(request, "پرداخت توسط درگاه تأیید نشد.")
        return redirect("shop:product_list")

    if (
        not settings.ZARINPAL.get("MERCHANT_ID")
        or not settings.ZARINPAL.get("VERIFY_URL")
    ):
        logger.error("ZarinPal verification settings are incomplete.")
        messages.error(request, "تنظیمات تأیید پرداخت کامل نیست.")
        return redirect("shop:product_list")

    order = get_object_or_404(Order, id=order_id)

    if order.payment_authority != authority:
        logger.warning(
            "Payment authority mismatch for order %s",
            order.id,
        )
        messages.error(request, "شناسه پرداخت با سفارش مطابقت ندارد.")
        return redirect("shop:product_list")

    if order.paid:
        return redirect("orders:order_success", order_id=order.id)

    if order.status not in ("pending", "expired"):
        messages.error(request, "وضعیت سفارش برای تأیید پرداخت معتبر نیست.")
        return redirect("shop:product_list")

    payload = {
        "merchant_id": settings.ZARINPAL["MERCHANT_ID"],
        "amount": int(order.total_price),
        "authority": authority,
        "currency": "IRT",
    }

    try:
        response = requests.post(
            settings.ZARINPAL["VERIFY_URL"],
            json=payload,
            timeout=15,
        )
        response.raise_for_status()
        result = response.json()

    except (requests.RequestException, ValueError):
        logger.exception(
            "ZarinPal verification request failed for order %s",
            order.id,
        )
        messages.error(
            request,
            "ارتباط با درگاه برای تأیید پرداخت ناموفق بود.",
        )
        return redirect("shop:product_list")

    if not isinstance(result, dict):
        messages.error(request, "پاسخ تأیید درگاه معتبر نیست.")
        return redirect("shop:product_list")

    data = result.get("data")

    if not isinstance(data, dict) or data.get("code") not in (100, 101):
        logger.warning(
            "ZarinPal verification rejected for order %s: %s",
            order.id,
            result.get("errors") or result.get("data") or {},
        )
        messages.error(request, "پرداخت توسط درگاه تأیید نشد.")
        return redirect("shop:product_list")

    ref_id = data.get("ref_id")

    if ref_id is None or not str(ref_id).strip():
        logger.error(
            "ZarinPal verification response has no ref_id for order %s",
            order.id,
        )
        messages.error(request, "شناسه پیگیری پرداخت دریافت نشد.")
        return redirect("shop:product_list")

    try:
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(
                id=order_id
            )

            if locked_order.payment_authority != authority:
                raise ValueError("Payment authority mismatch.")

            if locked_order.paid:
                return redirect(
                    "orders:order_success",
                    order_id=locked_order.id,
                )

            if locked_order.status not in ("pending", "expired"):
                raise ValueError("Order status is not eligible for payment.")

            items = list(
                locked_order.items.all().order_by("product_id")
            )
            if not items:
                raise ValueError("Cannot finalize payment for an empty order.")

            product_ids = sorted({
                item.product_id for item in items
            })

            locked_products = {
                product.id: product
                for product in Product.objects.select_for_update()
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

            locked_order.paid = True
            locked_order.payment_ref_id = str(ref_id).strip()

            if insufficient_stock:
                locked_order.status = "payment_review"

                logger.warning(
                    "Payment confirmed but order %s requires review. "
                    "Insufficient stock: %s",
                    locked_order.id,
                    ", ".join(insufficient_stock),
                )

            else:
                for item in items:
                    product = locked_products[item.product_id]
                    product.decrease_stock(item.quantity)

                locked_order.status = "paid"

            locked_order.save(
                update_fields=[
                    "paid",
                    "status",
                    "payment_ref_id",
                ]
            )

    except (ValidationError, ValueError) as exc:
        logger.exception(
            "Could not finalize payment for order %s: %s",
            order_id,
            str(exc),
        )
        messages.error(
            request,
            "ثبت نهایی پرداخت انجام نشد؛ سفارش نیازمند بررسی است.",
        )
        return redirect("shop:product_list")

    if insufficient_stock:
        messages.warning(
            request,
            "پرداخت تأیید شد، اما سفارش به دلیل کمبود موجودی نیازمند بررسی است.",
        )
    else:
        messages.success(request, "پرداخت با موفقیت تأیید شد.")

    return redirect(
        "orders:order_success",
        order_id=order_id,
    )



def order_success(request, order_id):
    order = get_accessible_order(request, order_id)
    return render(request, 'orders/order_success.html', {'order': order})



@require_POST
def order_cancel(request, order_id):
    order = get_accessible_order(request, order_id)

    try:
        cancel_order(order.id)

    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))

    else:
        messages.success(request, "سفارش با موفقیت لغو شد.")

    return redirect(
        "orders:order_success",
        order_id=order.id,
    )

@login_required
def my_orders_page(request):
    orders = (
        Order.objects
        .filter(user=request.user)
        .prefetch_related("items__product")
        .order_by("-created")
    )

    return render(
        request,
        "orders/my_orders.html",
        {"orders": orders},
    )
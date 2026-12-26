from django.db import models
from django.conf import settings
from datetime import timedelta
from django.utils import timezone


def order_expiry_time():
    return timezone.now() + timedelta(minutes=30)

class Order(models.Model):

    STATUS_CHOICES = [
        ('pending', 'در انتظار پرداخت'),
        ('paid', 'پرداخت شده'),
        ('processing', 'در حال آماده‌سازی'),
        ('shipped', 'ارسال شده'),
        ('delivered', 'تحویل شده'),
        ('cancelled', 'لغو شده'),
        ('expired', 'منقضی شده'),
        ('payment_review', 'نیازمند بررسی پرداخت'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='orders', on_delete=models.SET_NULL, null=True, blank=True)
    first_name = models.CharField(max_length=50, verbose_name="نام")
    last_name = models.CharField(max_length=50, verbose_name="نام خانوادگی")
    email = models.EmailField(verbose_name="ایمیل")
    address = models.CharField(max_length=255, verbose_name="آدرس")
    city = models.CharField(max_length=100, verbose_name="شهر")
    postcode = models.CharField(max_length=10, verbose_name="کد پستی")
    phone_number = models.CharField(max_length=11, verbose_name="شماره تماس")
    province = models.CharField(max_length=50, blank=True, null=True, verbose_name="استان")
    created = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ سفارش")
    paid = models.BooleanField(default=False, verbose_name="پرداخت شده")
    total_price = models.DecimalField(max_digits=12, decimal_places=2, default=0) 
    expires_at = models.DateTimeField(
    default=order_expiry_time,
    db_index=True,
    verbose_name="زمان انقضای سفارش"
    )

    payment_request_started_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان شروع درخواست پرداخت",
    )

    payment_authority = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="شناسه پرداخت"
    )

    payment_ref_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="شماره پیگیری پرداخت"
    )


    shipping_tracking_code = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="کد رهگیری مرسوله"
    )

    shipped_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="تاریخ ارسال"
    )

    delivered_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="تاریخ تحویل"
    )

    admin_note = models.TextField(
        blank=True,
        verbose_name="یادداشت مدیر"
    )

    class Meta:
        verbose_name = "سفارش"
        verbose_name_plural = "سفارش‌ها"

    def __str__(self):
        return f"Order #{self.id} - {self.get_status_display()}"

    @property
    def get_total_cost(self):
        return sum(item.price_at_purchase * item.quantity for item in self.items.all())

    status = models.CharField(
        max_length=20, 
        choices=STATUS_CHOICES, 
        default='pending'
    )


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey('shop.Product', related_name='order_items', on_delete=models.PROTECT)
    price_at_purchase = models.DecimalField(
            max_digits=12, 
            decimal_places=0,
            verbose_name="قیمت در لحظه خرید"
        )
    quantity = models.PositiveIntegerField(default=1, verbose_name="تعداد")
    class Meta:
        verbose_name = "آیتم سفارش"
        verbose_name_plural = "آیتم‌های سفارش"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="order_item_quantity_gt_zero",
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"


class PaymentAttempt(models.Model):

    GATEWAY_STATUS_CHOICES = [
        ("pending", "در انتظار پاسخ درگاه"),
        ("verified", "تأیید شده"),
        ("rejected", "رد شده"),
    ]

    PROCESSING_STATUS_CHOICES = [
        ("pending", "در انتظار ثبت نهایی"),
        ("completed", "ثبت نهایی شده"),
        ("review", "نیازمند بررسی"),
    ]

    order = models.ForeignKey(
        Order,
        related_name="payment_attempts",
        on_delete=models.PROTECT,
        verbose_name="سفارش",
    )

    authority = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="شناسه پرداخت درگاه",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        verbose_name="مبلغ پرداخت (تومان)",
    )

    gateway_status = models.CharField(
        max_length=20,
        choices=GATEWAY_STATUS_CHOICES,
        default="pending",
        db_index=True,
        verbose_name="وضعیت درگاه",
    )

    processing_status = models.CharField(
        max_length=20,
        choices=PROCESSING_STATUS_CHOICES,
        default="pending",
        db_index=True,
        verbose_name="وضعیت ثبت داخلی",
    )

    ref_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="شماره پیگیری",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="زمان ایجاد",
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان تأیید درگاه",
    )

    finalized_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان ثبت نهایی",
    )

    error_message = models.TextField(
        blank=True,
        verbose_name="شرح خطا",
    )

    class Meta:
        verbose_name = "تلاش پرداخت"
        verbose_name_plural = "تلاش‌های پرداخت"
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["authority"],
                condition=~models.Q(authority=""),
                name="unique_nonempty_payment_authority",
            ),
        ]

    def __str__(self):
        return f"PaymentAttempt #{self.pk} - Order #{self.order_id}"

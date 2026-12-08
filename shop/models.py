
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError


class Category(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام دسته‌بندی")
    slug = models.SlugField(unique=True, blank=True, verbose_name="اسلاگ")

    class Meta:
        verbose_name = "دسته‌بندی"
        verbose_name_plural = "دسته‌بندی‌ها"

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name='products',
        verbose_name="دسته‌بندی"
    )
    name = models.CharField(max_length=200, verbose_name="نام محصول")
    slug = models.SlugField(unique=True, blank=True, verbose_name="اسلاگ")
    description = models.TextField(verbose_name="توضیحات محصول")
    price = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        validators=[MinValueValidator(0)],
        verbose_name="قیمت (تومان)"
    )
    stock = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name="موجودی انبار"
    )
    image = models.ImageField(
        upload_to='products/',
        null=True,
        blank=True,
        verbose_name="تصویر اصلی محصول"
    )
    is_available = models.BooleanField(default=True, verbose_name="قابل فروش")
    created = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "محصول"
        verbose_name_plural = "محصولات"

    @property
    def is_in_stock(self):
        return self.stock > 0

    def __str__(self):
        return self.name

    def decrease_stock(self, quantity):
        if quantity <= 0:
            raise ValidationError("تعداد کاهش موجودی باید مثبت باشد.")

        if quantity > self.stock:
            raise ValidationError(
                f"موجودی کافی برای محصول {self.name} نیست."
            )

        self.stock -= quantity
        self.save(update_fields=["stock"])


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name="محصول"
    )
    image = models.ImageField(
        upload_to='products/gallery/',
        verbose_name="تصویر"
    )
    display_order = models.PositiveIntegerField(
        default=0,
        verbose_name="ترتیب نمایش"
    )

    class Meta:
        verbose_name = "تصویر تکمیلی محصول"
        verbose_name_plural = "تصاویر تکمیلی محصولات"
        ordering = ['display_order', 'id']

    def __str__(self):
        return f"تصویر {self.product.name} - {self.id}"


class ProductLike(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='likes',
        verbose_name="محصول"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='product_likes',
        verbose_name="کاربر"
    )
    created = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ثبت لایک"
    )

    class Meta:
        verbose_name = "لایک محصول"
        verbose_name_plural = "لایک‌های محصولات"
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'user'],
                name='unique_product_like_per_user'
            )
        ]
        ordering = ['-created']

    def __str__(self):
        return f"{self.user} - {self.product.name}"


class Banner(models.Model):
    title = models.CharField(
        max_length=200,
        verbose_name="عنوان بنر"
    )
    subtitle = models.TextField(
        blank=True,
        verbose_name="توضیحات بنر"
    )
    image = models.ImageField(
        upload_to="banners/",
        verbose_name="تصویر بنر"
    )
    button_text = models.CharField(
        max_length=100,
        default="مشاهده محصولات",
        verbose_name="متن دکمه"
    )
    button_url = models.CharField(
        max_length=500,
        blank=True,
        default="#products",
        verbose_name="لینک دکمه"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="فعال"
    )
    display_order = models.PositiveIntegerField(
        default=0,
        verbose_name="ترتیب نمایش"
    )
    start_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="شروع نمایش"
    )
    end_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="پایان نمایش"
    )

    class Meta:
        verbose_name = "بنر تبلیغاتی"
        verbose_name_plural = "بنرهای تبلیغاتی"
        ordering = ["display_order", "-id"]

    def __str__(self):
        return self.title

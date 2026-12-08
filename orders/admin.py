
from jalali_suite.admin import JalaliDateAdminMixin
from django.contrib import admin, messages
from django.db import transaction
from django.utils import timezone
from django.utils.html import format_html

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    raw_id_fields = ['product']
    extra = 0
    readonly_fields = ('price_at_purchase', 'quantity')


@admin.register(Order)
class OrderAdmin(JalaliDateAdminMixin, admin.ModelAdmin):
    jalali_widgets_for_gregorian_fields = True

    list_display = [
        'id',
        'get_full_name',
        'phone_number',
        'paid',
        'display_order_status',
        'shipping_tracking_code',
        'created',
    ]

    list_filter = [
        'status',
        'paid',
        'created',
        'city',
        'province',
    ]

    search_fields = [
        'first_name',
        'last_name',
        'phone_number',
        'shipping_tracking_code',
    ]

    inlines = [OrderItemInline]
    ordering = ['-created']
    list_per_page = 20

    actions = [
        'mark_processing',
        'mark_shipped',
        'mark_delivered',
    ]

    readonly_fields = [
        'shipped_at',
        'delivered_at',
    ]

    fieldsets = [
        ('اطلاعات مشتری', {
            'fields': (
                'user',
                'first_name',
                'last_name',
                'email',
                'phone_number',
                'address',
                'city',
                'province',
                'postcode',
            )
        }),
        ('اطلاعات سفارش', {
            'fields': (
                'created',
                'total_price',
                'paid',
                'status',
                'expires_at',
            )
        }),
        ('اطلاعات پرداخت', {
            'fields': (
                'payment_request_started_at',
                'payment_authority',
                'payment_ref_id',
            )
        }),
        ('اطلاعات ارسال', {
            'fields': (
                'shipping_tracking_code',
                'shipped_at',
                'delivered_at',
            )
        }),
        ('یادداشت مدیر', {
            'fields': ('admin_note',)
        }),
    ]

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        readonly.extend([
            'paid',
            'status',
            'created',
            'total_price',
            'expires_at',
            'payment_request_started_at',
            'payment_authority',
            'payment_ref_id',
        ])
        return readonly

    @admin.display(description='نام و نام خانوادگی')
    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}"

    @admin.display(description='وضعیت سفارش')
    def display_order_status(self, obj):
        status_colors = {
            'pending': 'orange',
            'paid': 'green',
            'processing': 'blue',
            'shipped': 'blue',
            'delivered': 'green',
            'cancelled': 'red',
            'expired': 'gray',
            'payment_review': 'darkorange',
        }

        color = status_colors.get(obj.status, 'black')

        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color,
            obj.get_status_display(),
        )

    def _change_order_status(
        self,
        request,
        queryset,
        expected_status,
        new_status,
    ):
        success_count = 0
        skipped_count = 0

        for selected_order in queryset:
            with transaction.atomic():
                order = Order.objects.select_for_update().get(
                    pk=selected_order.pk
                )

                if order.status != expected_status or not order.paid:
                    skipped_count += 1
                    continue

                if (
                    new_status == 'shipped'
                    and not order.shipping_tracking_code.strip()
                ):
                    skipped_count += 1
                    continue

                order.status = new_status

                if new_status == 'shipped':
                    order.shipped_at = timezone.now()

                elif new_status == 'delivered':
                    order.delivered_at = timezone.now()

                order.save(
                    update_fields=[
                        'status',
                        'shipped_at',
                        'delivered_at',
                    ]
                )

                success_count += 1

        if success_count:
            self.message_user(
                request,
                f'{success_count} سفارش با موفقیت به‌روزرسانی شد.',
                level=messages.SUCCESS,
            )

        if skipped_count:
            self.message_user(
                request,
                f'{skipped_count} سفارش تغییر نکرد؛ وضعیت، پرداخت یا کد رهگیری آن را بررسی کنید.',
                level=messages.WARNING,
            )

    @admin.action(description='انتقال سفارش‌های پرداخت‌شده به آماده‌سازی')
    def mark_processing(self, request, queryset):
        self._change_order_status(
            request,
            queryset,
            expected_status='paid',
            new_status='processing',
        )

    @admin.action(description='ثبت ارسال سفارش‌ها')
    def mark_shipped(self, request, queryset):
        self._change_order_status(
            request,
            queryset,
            expected_status='processing',
            new_status='shipped',
        )

    @admin.action(description='ثبت تحویل سفارش‌ها')
    def mark_delivered(self, request, queryset):
        self._change_order_status(
            request,
            queryset,
            expected_status='shipped',
            new_status='delivered',
        )

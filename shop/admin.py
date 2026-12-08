from jalali_suite.admin import JalaliDateAdminMixin
from django.contrib import admin
from django.utils.html import format_html

from .models import Category, Product, ProductImage, ProductLike, Banner


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'get_product_count']
    prepopulated_fields = {'slug': ('name',)}

    def get_product_count(self, obj):
        return obj.products.count()

    get_product_count.short_description = 'تعداد محصولات'


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ['image', 'display_order']
    ordering = ['display_order', 'id']
    verbose_name = "تصویر تکمیلی"
    verbose_name_plural = "گالری تصاویر محصول"


@admin.register(Product)
class ProductAdmin(JalaliDateAdminMixin, admin.ModelAdmin):
    jalali_widgets_for_gregorian_fields = True
    list_display = [
        'name',
        'category',
        'price',
        'stock',
        'status_tag',
        'is_available',
    ]
    list_filter = ['is_available', 'category', 'created']
    search_fields = ['name', 'description']
    list_editable = ['price', 'stock', 'is_available']
    prepopulated_fields = {'slug': ('name',)}
    list_per_page = 20
    inlines = [ProductImageInline]

    def display_price(self, obj):
        return f"{obj.price:,.0f} تومان"

    display_price.short_description = 'قیمت'

    def status_tag(self, obj):
        color = 'green' if obj.stock > 0 else 'red'
        text = 'موجود' if obj.stock > 0 else 'ناموجود'
        return format_html(
            '<b style="color: {};">{}</b>',
            color,
            text
        )

    status_tag.short_description = 'وضعیت انبار'


@admin.register(ProductLike)
class ProductLikeAdmin(JalaliDateAdminMixin, admin.ModelAdmin):
    jalali_widgets_for_gregorian_fields = True
    list_display = ['product', 'user', 'created']
    list_filter = ['created']
    search_fields = ['product__name', 'user__username']
    readonly_fields = ['product', 'user', 'created']


@admin.register(Banner)
class BannerAdmin(JalaliDateAdminMixin, admin.ModelAdmin):
    jalali_widgets_for_gregorian_fields = True
    list_display = [
        'title',
        'is_active',
        'display_order',
        'start_at',
        'end_at',
    ]

    list_filter = ['is_active']
    search_fields = ['title', 'subtitle']
    list_editable = ['is_active', 'display_order']
    ordering = ['display_order', '-id']

import re
from rest_framework import serializers
from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = OrderItem
        fields = ['product_name', 'price_at_purchase', 'quantity']

class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True) # نمایش آیتم‌ها در داخل سفارش
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = ['id', 'created', 'total_price', 'paid', 'status_display', 'items']


class OrderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ['first_name', 'last_name', 'email', 'address', 'city', 'postcode', 'phone_number', 'province']

    def validate_postcode(self, value):
        from .forms import normalize_digits

        value = normalize_digits(value)

        if not re.fullmatch(r'\d{10}', value):
            raise serializers.ValidationError(
                "کد پستی باید دقیقاً ۱۰ رقم باشد."
            )

        return value


    def validate_phone_number(self, value):
        from .forms import normalize_digits

        value = normalize_digits(value)

        if not re.fullmatch(r'09\d{9}', value):
            raise serializers.ValidationError(
                "شماره موبایل باید ۱۱ رقم باشد و با 09 شروع شود."
            )

        return value

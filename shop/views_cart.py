
from django.views.decorators.http import require_POST
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages

from .cart import Cart
from .models import Product



@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)

    if not product.is_available or product.stock <= 0:
        messages.error(
            request,
            f"محصول {product.name} در حال حاضر موجود نیست."
        )
        return redirect('shop:product_detail', pk=product.id)

    current_quantity = cart.cart.get(str(product.id), {}).get('quantity', 0)

    if current_quantity >= product.stock:
        messages.warning(
            request,
            f"حداکثر موجودی {product.name} برابر با {product.stock} عدد است."
        )
        return redirect('shop:cart_detail')

    cart.add(product=product, quantity=1)

    return redirect('shop:cart_detail')


def cart_detail(request):
    cart = Cart(request)
    return render(request, 'shop/cart_detail.html', {'cart': cart})


@require_POST
def cart_remove(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product)

    return redirect('shop:cart_detail')



@require_POST
def cart_update(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)

    try:
        quantity = int(request.POST.get('quantity', 0))
    except (ValueError, TypeError):
        quantity = 0

    if not product.is_available or product.stock <= 0:
        messages.error(
            request,
            f"محصول {product.name} در حال حاضر قابل خرید نیست."
        )
        cart.remove(product)
        return redirect('shop:cart_detail')

    if quantity > product.stock:
        messages.error(
            request,
            f"موجودی {product.name} محدود است. حداکثر {product.stock} عدد."
        )
        quantity = product.stock

    if quantity > 0:
        cart.add(product, override_quantity=quantity)
    else:
        cart.remove(product)

    return redirect('shop:cart_detail')

def checkout_view(request):
    cart = Cart(request)

    if not cart.cart:
        messages.warning(request, "سبد خرید شما خالی است.")
        return redirect('shop:cart_detail')

    is_valid, error_message = cart.validate_stock()

    if not is_valid:
        messages.error(request, error_message)
        return redirect('shop:cart_detail')

    context = {
        'cart': cart,
        'total_price': cart.get_total_price(),
    }

    return render(request, 'shop/checkout.html', context)

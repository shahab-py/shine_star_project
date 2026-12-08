
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from .models import Product, Category, ProductLike


def product_list(request):
    products = Product.objects.filter(is_available=True)

    return render(request, 'shop/product_list.html', {
        'products': products,
    })


def category_products(request, category_slug):
    category = get_object_or_404(Category, slug=category_slug)

    products = Product.objects.filter(
        category=category,
        is_available=True
    )

    return render(request, 'shop/product_list.html', {
        'products': products,
        'category': category,
    })


def home(request):
    products = Product.objects.all()

    return render(request, 'shop/home.html', {
        'products': products,
    })


def product_detail(request, pk):
    product = get_object_or_404(
        Product.objects.prefetch_related('images', 'likes'),
        pk=pk
    )

    product_images = product.images.all()

    is_liked = False
    if request.user.is_authenticated:
        is_liked = product.likes.filter(user=request.user).exists()

    return render(request, 'shop/product_detail.html', {
        'product': product,
        'product_images': product_images,
        'is_liked': is_liked,
        'like_count': product.likes.count(),
    })


@login_required
@require_POST
def product_like_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)

    like, created = ProductLike.objects.get_or_create(
        product=product,
        user=request.user
    )

    if not created:
        like.delete()

    return redirect('shop:product_detail', pk=product.pk)

from django.shortcuts import render, redirect
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponseRedirect
from .models import Product, Category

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
    return render(request, 'shop/home.html', {'products': products})


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, 'shop/product_detail.html', {'product': product})
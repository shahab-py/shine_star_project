
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import UserRegistrationForm, UserUpdateForm
from django.urls import reverse_lazy
from django.contrib.auth.views import PasswordChangeView, PasswordResetView, PasswordResetDoneView, PasswordResetConfirmView, PasswordResetCompleteView
from orders.models import Order
from shop.models import ProductLike
from .otp_services import verify_otp, issue_otp
from django.views.decorators.http import require_POST
from django.db import transaction

def register_view(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)

        if form.is_valid():
            user = form.save(commit=False)
            user.is_verified = False
            user.save()

            try:
                issue_otp(user)

            except (RuntimeError, ValueError) as exc:
                user.delete()

                if isinstance(exc, ValueError):
                    messages.error(request, str(exc))
                else:
                    messages.error(
                        request,
                        "سرویس ارسال پیامک هنوز راه‌اندازی نشده است."
                    )

                return render(
                    request,
                    'accounts/register.html',
                    {'form': form},
                )

            request.session['pending_verification_user_id'] = user.id

            messages.info(
                request,
                "ثبت‌نام انجام شد. لطفاً کد تأیید شماره موبایل را وارد کنید."
            )
            return redirect('accounts:verify_phone')

        messages.error(request, "خطا در ثبت‌نام. لطفاً فرم را بررسی کنید.")

    else:
        form = UserRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})

def verify_phone_view(request):
    user_id = request.session.get('pending_verification_user_id')

    if not user_id:
        messages.error(request, "درخواست تأیید شماره موبایل معتبر نیست.")
        return redirect('accounts:register')

    from .models import User

    try:
        user = User.objects.get(
            id=user_id,
            is_active=True,
            is_verified=False,
        )
    except User.DoesNotExist:
        request.session.pop('pending_verification_user_id', None)
        messages.error(request, "حساب کاربری برای تأیید پیدا نشد.")
        return redirect('accounts:register')

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()

        with transaction.atomic():
            is_valid = verify_otp(user, code)

            if is_valid:
                user.is_verified = True
                user.save(update_fields=['is_verified'])

        if is_valid:
            request.session.pop('pending_verification_user_id', None)
            login(request, user)
            messages.success(request, "شماره موبایل با موفقیت تأیید شد.")
            return redirect('shop:home')
        messages.error(request, "کد تأیید نامعتبر یا منقضی شده است.")

    return render(
        request,
        'accounts/verify_phone.html',
        {'phone_number': user.phone_number},
    )


@require_POST
def resend_otp_view(request):
    user_id = request.session.get('pending_verification_user_id')

    if not user_id:
        messages.error(
            request,
            "درخواست ارسال مجدد کد معتبر نیست."
        )
        return redirect('accounts:register')

    from .models import User

    try:
        user = User.objects.get(
            id=user_id,
            is_active=True,
            is_verified=False,
        )
    except User.DoesNotExist:
        request.session.pop('pending_verification_user_id', None)
        messages.error(
            request,
            "حساب کاربری برای تأیید پیدا نشد."
        )
        return redirect('accounts:register')

    try:
        issue_otp(user)

    except ValueError as exc:
        messages.warning(request, str(exc))

    except RuntimeError:
        messages.error(
            request,
            "ارسال پیامک با مشکل مواجه شد. لطفاً بعداً تلاش کنید."
        )

    else:
        messages.success(
            request,
            "کد تأیید جدید برای شما ارسال شد."
        )

    return redirect('accounts:verify_phone')

@login_required(login_url='accounts:login')
def profile_view(request):
    user = request.user

    orders = Order.objects.filter(user=user).order_by('-created')
    recent_orders = orders[:5]

    liked_products = ProductLike.objects.filter(
        user=user
    ).select_related(
        'product',
        'product__category'
    ).prefetch_related(
        'product__images'
    ).order_by('-created')

    context = {
        'orders': recent_orders,
        'orders_count': orders.count(),
        'liked_products': liked_products,
        'liked_products_count': liked_products.count(),
    }

    return render(request, 'accounts/profile.html', context)

@login_required(login_url='accounts:login')
def profile_edit_view(request):
    if request.method == 'POST':
        form = UserUpdateForm(
            request.POST,
            request.FILES,
            instance=request.user
        )
        if form.is_valid():
            form.save()
            messages.success(request, 'پروفایل شما با موفقیت بروزرسانی شد.')
            return redirect('accounts:profile')
        else:
            messages.error(request, 'خطا در بروزرسانی پروفایل.')
    else:
        form = UserUpdateForm(instance=request.user)
    
    return render(request, 'accounts/profile_edit.html', {'form': form})
@require_POST
def custom_logout(request):
    logout(request)
    messages.success(request, "با موفقیت خارج شدید.")
    return redirect('shop:home')


class CustomPasswordChangeView(PasswordChangeView):
    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('accounts:password_change_done')
    
    def form_valid(self, form):
        messages.success(self.request, "رمز عبور با موفقیت تغییر کرد!")
        return super().form_valid(form)


class CustomPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset.html'
    email_template_name = 'accounts/password_reset_email.html'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')

class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')

class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'

from django.shortcuts import render

# Create your views here.
"""
Authentication views for BSA Door to Door.
- Login with role-based redirect
- Logout
- Account lockout handling
- Self-signup (agent/warehouse) with admin approval gate
- Password reset (Django's built-in flow, styled to match this project)
"""
import logging
from django.contrib.auth import login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth import views as auth_views
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.views import View
from .forms import BSALoginForm

logger = logging.getLogger('apps.accounts')
User = get_user_model()
from apps.core.throttle import client_ip, too_many, throttled_response  # noqa: E402


def get_client_ip(request):
    return client_ip(request)  # trusts X-Forwarded-For only for TRUSTED_PROXY_COUNT proxies


@method_decorator([never_cache], name='dispatch')
class LoginView(View):
    """
    Handles GET (show form) and POST (authenticate).
    On success, redirects to the user's role-appropriate dashboard.
    On failure, increments lockout counter.
    """
    template_name = 'accounts/login.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect(request.user.dashboard_url)
        form = BSALoginForm(request)
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect(request.user.dashboard_url)

        if too_many(request, 'login', [(30, 600, ''), (8, 600, request.POST.get('username', ''))]):
            return throttled_response()
        form = BSALoginForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()
            ip = get_client_ip(request)

            # Set session expiry based on remember_me
            if not form.cleaned_data.get('remember_me'):
                request.session.set_expiry(0)   # Expires when browser closes
            else:
                request.session.set_expiry(86400)

            login(request, user)
            user.record_login(ip_address=ip)

            logger.info(f'Successful login: {user.username} [{user.role}] from {ip}')
            messages.success(request, f'Welcome back, {user.get_full_name_or_username()}!')

            # Honour ?next= param if safe -- but never for admins, so a
            # stray ?next=/agent/ (e.g. from an old bookmark or a bounce
            # off a protected agent page) can't override an admin's own
            # dashboard routing. Agents/warehouse can still be sent back
            # into their own area via a legitimate next link.
            next_url = request.GET.get('next', '')
            if (
                not user.is_admin_user
                and next_url
                and next_url.startswith('/')
                and not next_url.startswith('//')
                and next_url.startswith('/agent/')
            ):
                return redirect(next_url)

            return redirect(user.dashboard_url)

        else:
            # Track failed attempts against the username attempted
            username = request.POST.get('username', '').strip()
            codes = {e.code for e in form.non_field_errors().as_data()}
            if username and 'pending' not in codes:
                try:
                    attempted_user = User.objects.get(username=username)
                    attempted_user.record_failed_login()
                except User.DoesNotExist:
                    pass
            ip = get_client_ip(request)
            logger.warning(f'Failed login attempt for username="{username}" from {ip}')

        return render(request, self.template_name, {'form': form}, status=400)


@require_http_methods(['GET', 'POST'])
@login_required
def logout_view(request):
    username = request.user.username
    logout(request)
    logger.info(f'User {username} logged out')
    messages.info(request, 'You have been signed out.')
    return redirect('accounts:login')


# --- SIGNUP ----------------------------------------------------

@method_decorator([never_cache], name='dispatch')
class SignupView(View):
    """
    Self-signup for agent/warehouse staff only (never admin — that role is
    only ever created directly by an existing admin via worker_create).

    New accounts are created with is_approved=False and cannot log in
    until an admin approves them (admin_panel worker_approve). The login
    form enforces this in BSALoginForm.confirm_login_allowed().
    """
    template_name = 'accounts/signup.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect(request.user.dashboard_url)
        from .forms import SignupForm
        form = SignupForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect(request.user.dashboard_url)

        from .forms import SignupForm
        if too_many(request, 'signup', [(10, 3600, '')]):
            return throttled_response()
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()  # SignupForm.save() sets is_approved=False
            logger.info(f'New signup (pending approval): {user.username} [{user.role}]')
            messages.success(request, 'Account created. You can now log in.')
            return redirect('accounts:login')

        return render(request, self.template_name, {'form': form}, status=400)


def signup_pending(request):
    """Simple confirmation page shown right after a successful signup submission."""
    return render(request, 'accounts/signup_pending.html')


# --- PASSWORD RESET ---------------------------------------------
# Django's built-in flow, subclassed only to point at our own
# navy/gold-styled templates instead of the default admin-styled ones.

class BSAPasswordResetView(auth_views.PasswordResetView):
    template_name = 'accounts/password_reset.html'
    email_template_name = 'accounts/password_reset_email.html'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')

    def post(self, request, *args, **kwargs):
        if too_many(request, 'reset', [(6, 3600, ''), (3, 3600, request.POST.get('email', ''))]):
            return throttled_response()
        return super().post(request, *args, **kwargs)


class BSAPasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class BSAPasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')


class BSAPasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
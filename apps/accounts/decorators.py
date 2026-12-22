"""
Role-based access decorators.
Use these on every view that requires a specific role.

Usage:
    @login_required
    @admin_required
    def my_admin_view(request): ...

    @login_required
    @agent_required
    def my_agent_view(request): ...
"""
import logging
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

logger = logging.getLogger('apps.accounts')


def role_required(*roles):
    """
    Generic role decorator. Raises 403 if user's role is not in `roles`.
    Always combine with @login_required.
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('accounts:login')
            if request.user.role not in roles:
                logger.warning(
                    f'Permission denied: user={request.user.username} '
                    f'role={request.user.role} tried to access {request.path}'
                )
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def admin_required(view_func):
    """Only admin role can access."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not request.user.is_admin_user:
            logger.warning(
                f'Admin access denied: user={request.user.username} '
                f'role={request.user.role} path={request.path}'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def agent_required(view_func):
    """
    Agent role only (warehouse has its own portal).
    Admins can also access agent-only views — admins are the highest
    privilege role and need to be able to view/oversee agent activity
    directly (not just via the admin-panel summary pages), without a
    separate role check being triggered here.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not (request.user.is_admin_user or request.user.is_agent_user):
            logger.warning(
                f'Agent access denied: user={request.user.username} '
                f'role={request.user.role} path={request.path}'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def receipt_permission_required(view_func):
    """Only admin and warehouse can generate receipts. Agents can only view."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        u = request.user
        if not (u.is_admin_user or u.is_warehouse_user):
            logger.warning(
                f'Receipt permission denied: user={u.username} path={request.path}'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def active_required(view_func):
    """Block deactivated users from accessing any authenticated view."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_active:
            logger.warning(f'Inactive user {request.user.username} tried to access {request.path}')
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper

def warehouse_required(view_func):
    """
    Warehouse role only (UK-based, separate portal from agents).
    Admins can also access — same override rationale as agent_required.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not (request.user.is_admin_user or request.user.is_warehouse_user):
            logger.warning(
                f'Warehouse access denied: user={request.user.username} '
                f'role={request.user.role} path={request.path}'
            )
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper

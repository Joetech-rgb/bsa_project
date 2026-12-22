"""
Custom authentication backend for BSA Door to Door.
"""
from django.contrib.auth.backends import ModelBackend


class AllowInactiveModelBackend(ModelBackend):
    """
    Identical to Django's default ModelBackend, except it does not filter
    out is_active=False users at the authenticate() step.

    By default, ModelBackend.user_can_authenticate() returns False for
    inactive users, which makes authenticate() return None for them.
    AuthenticationForm.clean() then never receives a user object and
    raises Django's generic "invalid_login" error -- BSALoginForm's
    confirm_login_allowed() (which raises a specific "account deactivated"
    message) never even runs.

    Returning True here lets password-matching proceed normally for
    inactive users too, so confirm_login_allowed() gets the chance to
    raise its specific, more helpful message instead.
    """
    def user_can_authenticate(self, user):
        return True

    def get_user(self, user_id):
        """
        Called on EVERY request to turn the session into a user.
        authenticate() (login time) stays permissive so the login form can
        show its specific "deactivated" message, but an already-logged-in
        session must stop working the moment an admin deactivates the user.
        """
        user = super().get_user(user_id)
        if user is not None and not user.is_active:
            return None
        return user

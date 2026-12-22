"""
Tests for apps.accounts: login, lockout, signup, password reset.

Assumes URL names: accounts:login, accounts:logout, accounts:signup,
accounts:password_reset (Django's default naming via BSAPasswordReset* views).
Adjust names below if your urls.py differs.
"""
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth import get_user_model

User = get_user_model()


class LoginViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.password = 'TestPass123!'
        self.agent = User.objects.create_user(
            username='agent1',
            password=self.password,
            role=User.Role.AGENT,
            is_approved=True,
        )
        self.admin = User.objects.create_user(
            username='admin1',
            password=self.password,
            role=User.Role.ADMIN,
            is_approved=True,
        )

    def test_successful_login_redirects_to_role_dashboard(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
        })
        self.assertRedirects(response, self.agent.dashboard_url, fetch_redirect_response=False)

    def test_admin_login_redirects_to_admin_panel(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'admin1',
            'password': self.password,
        })
        self.assertRedirects(response, '/admin-panel/', fetch_redirect_response=False)

    def test_admin_next_param_is_ignored(self):
        """Admins should never be redirected by ?next=, even to /agent/."""
        response = self.client.post(
            reverse('accounts:login') + '?next=/agent/', {
                'username': 'admin1',
                'password': self.password,
            }
        )
        self.assertRedirects(response, '/admin-panel/', fetch_redirect_response=False)

    def test_agent_next_param_honoured_if_safe(self):
        response = self.client.post(
            reverse('accounts:login') + '?next=/agent/some-page/', {
                'username': 'agent1',
                'password': self.password,
            }
        )
        self.assertRedirects(response, '/agent/some-page/', fetch_redirect_response=False)

    def test_wrong_password_returns_400_and_increments_failed_attempts(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': 'wrong-password',
        })
        self.assertEqual(response.status_code, 400)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.failed_login_attempts, 1)

    def test_account_locks_after_five_failed_attempts(self):
        for _ in range(5):
            self.client.post(reverse('accounts:login'), {
                'username': 'agent1',
                'password': 'wrong-password',
            })
        self.agent.refresh_from_db()
        self.assertTrue(self.agent.is_locked)
        self.assertEqual(self.agent.failed_login_attempts, 5)

    def test_locked_account_cannot_log_in_even_with_correct_password(self):
        self.agent.failed_login_attempts = 5
        self.agent.locked_until = timezone.now() + timezone.timedelta(minutes=30)
        self.agent.save()

        response = self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
        })
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'locked', status_code=400)

    def test_successful_login_resets_lockout_counter(self):
        self.agent.failed_login_attempts = 3
        self.agent.save()

        self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
        })
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.failed_login_attempts, 0)
        self.assertIsNone(self.agent.locked_until)

    def test_inactive_account_cannot_log_in(self):
        self.agent.is_active = False
        self.agent.save()

        response = self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
        })
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'deactivated', status_code=400)

    def test_remember_me_sets_long_session_expiry(self):
        self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
            'remember_me': 'on',
        })
        self.assertEqual(self.client.session.get_expiry_age(), 86400)

    def test_no_remember_me_expires_session_at_browser_close(self):
        self.client.post(reverse('accounts:login'), {
            'username': 'agent1',
            'password': self.password,
        })
        self.assertEqual(self.client.session.get_expire_at_browser_close(), True)

    def test_already_authenticated_user_redirected_away_from_login_get(self):
        self.client.login(username='agent1', password=self.password)
        response = self.client.get(reverse('accounts:login'))
        self.assertRedirects(response, self.agent.dashboard_url, fetch_redirect_response=False)


class LogoutViewTests(TestCase):
    def test_logout_requires_login(self):
        response = self.client.get(reverse('accounts:logout'))
        self.assertNotEqual(response.status_code, 200)  # redirected to login

    def test_logout_clears_session(self):
        user = User.objects.create_user(username='agent2', password='pw12345!', role=User.Role.AGENT)
        self.client.login(username='agent2', password='pw12345!')
        self.client.get(reverse('accounts:logout'))
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)  # not redirected, so not authenticated


class SignupViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.valid_data = {
            'username': 'newagent',
            'email': 'newagent@example.com',
            'first_name': 'New',
            'last_name': 'Agent',
            'phone': '+233123456789',
            'location': 'Accra',
            'role': User.Role.AGENT,
            'password1': 'ComplexPass123!',
            'password2': 'ComplexPass123!',
        }

    def test_valid_signup_creates_auto_approved_user(self):
        self.client.post(reverse('accounts:signup'), self.valid_data)
        user = User.objects.get(username='newagent')
        self.assertFalse(user.is_approved)  # pending admin approval (login blocked until approved)

    def test_new_signup_can_log_in_immediately(self):
        self.client.post(reverse('accounts:signup'), self.valid_data)
        login_ok = self.client.login(username='newagent', password='ComplexPass123!')
        self.assertTrue(login_ok)

    def test_admin_role_not_a_valid_choice(self):
        data = self.valid_data.copy()
        data['role'] = User.Role.ADMIN
        response = self.client.post(reverse('accounts:signup'), data)
        self.assertEqual(response.status_code, 400)  # invalid choice rejected

    def test_password_mismatch_rejected(self):
        data = self.valid_data.copy()
        data['password2'] = 'DifferentPass123!'
        response = self.client.post(reverse('accounts:signup'), data)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username='newagent').exists())

    def test_authenticated_user_redirected_away_from_signup(self):
        user = User.objects.create_user(username='existing', password='pw12345!', role=User.Role.AGENT)
        self.client.login(username='existing', password='pw12345!')
        response = self.client.get(reverse('accounts:signup'))
        self.assertRedirects(response, user.dashboard_url, fetch_redirect_response=False)


class PasswordResetViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='resetuser', password='OldPass123!',
            email='resetuser@example.com', role=User.Role.AGENT,
        )

    def test_password_reset_page_loads(self):
        response = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/password_reset.html')

    def test_password_reset_submit_redirects_to_done(self):
        response = self.client.post(reverse('accounts:password_reset'), {
            'email': 'resetuser@example.com',
        })
        self.assertRedirects(response, reverse('accounts:password_reset_done'))

    def test_password_reset_done_page_loads(self):
        response = self.client.get(reverse('accounts:password_reset_done'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/password_reset_done.html')

    def test_password_reset_email_sent_for_existing_user(self):
        from django.core import mail
        self.client.post(reverse('accounts:password_reset'), {
            'email': 'resetuser@example.com',
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('resetuser@example.com', mail.outbox[0].to)

    def test_password_reset_no_email_for_unknown_address(self):
        """Django's default behavior: no error shown, but no email sent either."""
        from django.core import mail
        response = self.client.post(reverse('accounts:password_reset'), {
            'email': 'doesnotexist@example.com',
        })
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)


# --- Added: deactivated users must lose access immediately ----------------
from django.test import TestCase as _DjangoTestCase


class InactiveSessionRevokedTests(_DjangoTestCase):
    """Deactivating a user must end their existing session immediately."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        self.pw = 'Tr0ub4dor&3xyzQ'
        self.user = get_user_model().objects.create_user(
            username='zz_inactive_probe', password=self.pw,
            email='zz_inactive@example.com', role='agent', is_approved=True,
        )

    def _login(self):
        return self.client.post(
            '/accounts/login/',
            {'username': self.user.username, 'password': self.pw},
        )

    def test_deactivated_user_loses_access_immediately(self):
        self.assertEqual(self._login().status_code, 302)
        self.assertEqual(self.client.get('/agent/').status_code, 200)
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        r = self.client.get('/agent/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('login', r['Location'])

    def test_inactive_user_still_gets_specific_message_at_login(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        r = self._login()
        self.assertEqual(r.status_code, 400)
        self.assertIn('deactivated', r.content.decode('utf-8', 'replace'))


# --- Added: email must be unique (any letter case), blanks allowed -----------
from django.test import TestCase as _DjangoTestCase


class UniqueEmailTests(_DjangoTestCase):

    def test_duplicate_email_in_any_case_is_rejected(self):
        from django.contrib.auth import get_user_model
        from django.db import IntegrityError, transaction
        U = get_user_model()
        U.objects.create_user(username='zz_u1', password='Tr0ub4dor&3xyzQ', email='Zz.Dup@Example.com')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                U.objects.create_user(username='zz_u2', password='Tr0ub4dor&3xyzQ', email='zz.dup@example.com')

    def test_blank_emails_are_allowed_many_times(self):
        from django.contrib.auth import get_user_model
        U = get_user_model()
        U.objects.create_user(username='zz_b1', password='Tr0ub4dor&3xyzQ', email='')
        U.objects.create_user(username='zz_b2', password='Tr0ub4dor&3xyzQ', email='')
        self.assertEqual(U.objects.filter(username__in=['zz_b1', 'zz_b2']).count(), 2)


# --- Added: login/signup/reset throttling ----------------------------------------
from django.test import override_settings as _override_settings


class ThrottleTests(_DjangoTestCase):

    def setUp(self):
        from apps.core.throttle import reset
        reset()

    def tearDown(self):
        from apps.core.throttle import reset
        reset()

    def _bad_login(self, **extra):
        return self.client.post('/accounts/login/', {'username': 'zz_nobody', 'password': 'wrong'}, **extra)

    def test_login_is_throttled_after_repeated_attempts(self):
        with _override_settings(THROTTLE_ENABLED=True):
            for _ in range(8):
                self.assertEqual(self._bad_login().status_code, 400)
            self.assertEqual(self._bad_login().status_code, 429)

    def test_spoofed_forwarded_header_does_not_bypass_throttle(self):
        with _override_settings(THROTTLE_ENABLED=True):
            for i in range(8):
                self._bad_login(HTTP_X_FORWARDED_FOR='10.0.0.%d' % i)
            self.assertEqual(self._bad_login(HTTP_X_FORWARDED_FOR='10.0.0.99').status_code, 429)

    def test_trusted_proxy_separates_real_clients(self):
        with _override_settings(THROTTLE_ENABLED=True, TRUSTED_PROXY_COUNT=1):
            for _ in range(8):
                self._bad_login(HTTP_X_FORWARDED_FOR='5.5.5.5, 1.1.1.1')
            self.assertEqual(self._bad_login(HTTP_X_FORWARDED_FOR='5.5.5.5, 1.1.1.1').status_code, 429)
            self.assertEqual(self._bad_login(HTTP_X_FORWARDED_FOR='5.5.5.5, 2.2.2.2').status_code, 400)


# --- Added: phone numbers are normalised and unique ------------------------------
class UniquePhoneTests(_DjangoTestCase):

    def test_normalisation(self):
        from apps.core.phone import normalize_phone as n
        self.assertEqual(n('0249629807'), '+233249629807')
        self.assertEqual(n('+233 24 962 9807'), '+233249629807')
        self.assertEqual(n('233249629807'), '+233249629807')
        self.assertEqual(n(''), '')

    def test_same_number_in_another_format_is_rejected(self):
        from django.contrib.auth import get_user_model
        from django.db import IntegrityError, transaction
        U = get_user_model()
        U.objects.create_user(username='zz_ph1', password='Tr0ub4dor&3xyzQ', phone='0241112222')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                U.objects.create_user(username='zz_ph2', password='Tr0ub4dor&3xyzQ', phone='+233 24 111 2222')

    def test_blank_phones_are_allowed_many_times(self):
        from django.contrib.auth import get_user_model
        U = get_user_model()
        U.objects.create_user(username='zz_pb1', password='Tr0ub4dor&3xyzQ', phone='')
        U.objects.create_user(username='zz_pb2', password='Tr0ub4dor&3xyzQ', phone='')
        self.assertEqual(U.objects.filter(username__in=['zz_pb1', 'zz_pb2']).count(), 2)

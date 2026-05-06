"""
Auth endpoint tests: register, login, logout, token refresh/verify, me, change-password.
"""
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

REGISTER_URL = '/api/v1/auth/register/'
LOGIN_URL = '/api/v1/auth/login/'
LOGOUT_URL = '/api/v1/auth/logout/'
REFRESH_URL = '/api/v1/auth/refresh/'
VERIFY_URL = '/api/v1/auth/verify/'
ME_URL = '/api/v1/auth/me/'
CHANGE_PW_URL = '/api/v1/auth/change-password/'


def _make_user(email='test@example.com', password='ValidPass99', role='viewer'):
    return User.objects.create_user(
        email=email,
        username=email.split('@')[0],
        password=password,
        role=role,
    )


def _register_payload(**overrides):
    base = {
        'email': 'newuser@example.com',
        'username': 'newuser',
        'password': 'ValidPass99',
        'password_confirm': 'ValidPass99',
        'first_name': 'New',
        'last_name': 'User',
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

class TestRegister(APITestCase):
    def test_valid_registration_creates_user(self):
        resp = self.client.post(REGISTER_URL, _register_payload())
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(email='newuser@example.com').exists())

    def test_duplicate_email_rejected(self):
        _make_user(email='newuser@example.com')
        resp = self.client.post(REGISTER_URL, _register_payload())
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_mismatch_rejected(self):
        resp = self.client.post(
            REGISTER_URL, _register_payload(password_confirm='WrongPass99')
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password_confirm', resp.data)

    def test_password_too_short_rejected(self):
        resp = self.client.post(
            REGISTER_URL, _register_payload(password='short', password_confirm='short')
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registration_default_role_is_viewer(self):
        self.client.post(REGISTER_URL, _register_payload())
        user = User.objects.get(email='newuser@example.com')
        self.assertEqual(user.role, 'viewer')

    def test_password_not_returned_in_response(self):
        resp = self.client.post(REGISTER_URL, _register_payload())
        self.assertNotIn('password', resp.data)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

class TestLogin(APITestCase):
    def setUp(self):
        self.user = _make_user(email='login@example.com', password='LoginPass99')

    def test_valid_credentials_return_tokens(self):
        resp = self.client.post(LOGIN_URL, {'email': 'login@example.com', 'password': 'LoginPass99'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
        self.assertIn('refresh', resp.data)

    def test_wrong_password_rejected(self):
        resp = self.client.post(LOGIN_URL, {'email': 'login@example.com', 'password': 'Wrong99'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_nonexistent_user_rejected(self):
        resp = self.client.post(LOGIN_URL, {'email': 'ghost@example.com', 'password': 'Pass1234'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_user_rejected(self):
        self.user.is_active = False
        self.user.save()
        resp = self.client.post(LOGIN_URL, {'email': 'login@example.com', 'password': 'LoginPass99'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_email_field_rejected(self):
        resp = self.client.post(LOGIN_URL, {'password': 'LoginPass99'})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# Token refresh
# ---------------------------------------------------------------------------

class TestTokenRefresh(APITestCase):
    def setUp(self):
        self.user = _make_user()
        self.refresh_token = str(RefreshToken.for_user(self.user))

    def test_valid_refresh_returns_new_access_token(self):
        resp = self.client.post(REFRESH_URL, {'refresh': self.refresh_token})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)

    def test_invalid_refresh_token_rejected(self):
        resp = self.client.post(REFRESH_URL, {'refresh': 'not-a-real-token'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Token verify
# ---------------------------------------------------------------------------

class TestTokenVerify(APITestCase):
    def setUp(self):
        user = _make_user()
        self.access_token = str(RefreshToken.for_user(user).access_token)

    def test_valid_access_token_verified(self):
        resp = self.client.post(VERIFY_URL, {'token': self.access_token})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_invalid_token_rejected(self):
        resp = self.client.post(VERIFY_URL, {'token': 'garbage.token.here'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Logout (token blacklist)
# ---------------------------------------------------------------------------

class TestLogout(APITestCase):
    def setUp(self):
        self.user = _make_user()
        tokens = RefreshToken.for_user(self.user)
        self.access_token = str(tokens.access_token)
        self.refresh_token = str(tokens)

    def test_logout_blacklists_refresh_token(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.access_token}')
        resp = self.client.post(LOGOUT_URL, {'refresh': self.refresh_token})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_blacklisted_token_cannot_refresh(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.access_token}')
        self.client.post(LOGOUT_URL, {'refresh': self.refresh_token})
        resp = self.client.post(REFRESH_URL, {'refresh': self.refresh_token})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Me endpoint
# ---------------------------------------------------------------------------

class TestMeEndpoint(APITestCase):
    def setUp(self):
        self.user = _make_user(email='me@example.com')
        tokens = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens.access_token}')

    def test_get_returns_own_profile(self):
        resp = self.client.get(ME_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['email'], 'me@example.com')

    def test_get_includes_role(self):
        resp = self.client.get(ME_URL)
        self.assertIn('role', resp.data)

    def test_patch_updates_name(self):
        resp = self.client.patch(ME_URL, {'first_name': 'Updated'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['first_name'], 'Updated')

    def test_patch_cannot_change_role(self):
        resp = self.client.patch(ME_URL, {'role': 'admin'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.role, 'admin')

    def test_unauthenticated_cannot_access_me(self):
        self.client.credentials()
        resp = self.client.get(ME_URL)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Change password
# ---------------------------------------------------------------------------

class TestChangePassword(APITestCase):
    def setUp(self):
        self.user = _make_user(email='pwchange@example.com', password='OldPass99')
        tokens = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens.access_token}')

    def test_valid_change_succeeds(self):
        resp = self.client.post(CHANGE_PW_URL, {
            'old_password': 'OldPass99',
            'new_password': 'NewPass99!',
            'new_password_confirm': 'NewPass99!',
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPass99!'))

    def test_wrong_old_password_rejected(self):
        resp = self.client.post(CHANGE_PW_URL, {
            'old_password': 'WrongOld99',
            'new_password': 'NewPass99!',
            'new_password_confirm': 'NewPass99!',
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_new_password_mismatch_rejected(self):
        resp = self.client.post(CHANGE_PW_URL, {
            'old_password': 'OldPass99',
            'new_password': 'NewPass99!',
            'new_password_confirm': 'DifferentPass99!',
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('new_password_confirm', resp.data)

    def test_new_password_too_short_rejected(self):
        resp = self.client.post(CHANGE_PW_URL, {
            'old_password': 'OldPass99',
            'new_password': 'short',
            'new_password_confirm': 'short',
        })
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthenticated_cannot_change_password(self):
        self.client.credentials()
        resp = self.client.post(CHANGE_PW_URL, {
            'old_password': 'OldPass99',
            'new_password': 'NewPass99!',
            'new_password_confirm': 'NewPass99!',
        })
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

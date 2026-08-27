from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.models import User
from rest_framework.test import APITestCase, APIRequestFactory
from rest_framework import status
from apps.accounts.models import Profile, Role, EmailOTP
from apps.accounts.services import issue_and_send_otp, hash_otp
from apps.accounts.permissions import IsVerified, IsSeeker, IsFacilitator


class AccountAuthTests(APITestCase):

    def setUp(self):
        self.signup_url = '/api/auth/signup/'
        self.verify_url = '/api/auth/verify-email/'
        self.resend_url = '/api/auth/resend-otp/'
        self.login_url = '/api/auth/login/'
        self.refresh_url = '/api/auth/refresh/'
        self.factory = APIRequestFactory()

    # -------------------------------------------------------------------------
    # SIGNUP TESTS
    # -------------------------------------------------------------------------
    def test_signup_valid_seeker(self):
        payload = {
            "email": "  TEST.seeker@Example.COM ",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['code'], 'user_registered')
        self.assertNotIn('otp', response.data)
        self.assertNotIn('username', response.data)

        # Check DB User & Profile
        normalized_email = "test.seeker@example.com"
        user = User.objects.get(username=normalized_email)
        self.assertEqual(user.email, normalized_email)
        self.assertTrue(user.check_password("StrongPassword123!"))
        self.assertNotEqual(user.password, "StrongPassword123!")  # Password MUST be hashed
        self.assertEqual(user.profile.role, Role.SEEKER)
        self.assertFalse(user.profile.is_verified)

        # Verify OTP was created
        otp_record = EmailOTP.objects.filter(user=user).first()
        self.assertIsNotNone(otp_record)
        self.assertFalse(otp_record.is_used)

    def test_signup_rejects_username_in_request(self):
        payload = {
            "username": "custom_username",
            "email": "user@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'username_not_accepted')

    def test_signup_missing_email(self):
        payload = {
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'validation_error')

    def test_signup_invalid_email_format(self):
        payload = {
            "email": "invalid-email-string",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'validation_error')

    def test_signup_weak_password(self):
        payload = {
            "email": "user@example.com",
            "password": "123",
            "role": "SEEKER"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'weak_password')

    def test_signup_invalid_role(self):
        payload = {
            "email": "user@example.com",
            "password": "StrongPassword123!",
            "role": "ADMIN"
        }
        response = self.client.post(self.signup_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'validation_error')

    def test_signup_case_insensitive_duplicate_email(self):
        payload1 = {
            "email": "dupuser@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, payload1, format='json')

        payload2 = {
            "email": "DUPUSER@EXAMPLE.COM",
            "password": "AnotherPassword123!",
            "role": "FACILITATOR"
        }
        response = self.client.post(self.signup_url, payload2, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'duplicate_email')

    # -------------------------------------------------------------------------
    # VERIFICATION TESTS
    # -------------------------------------------------------------------------
    def test_verify_email_success(self):
        signup_payload = {
            "email": "verifytest@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="verifytest@example.com")

        # Inject known OTP code
        otp_record = EmailOTP.objects.get(user=user)
        known_otp = "123456"
        otp_record.otp_hash = hash_otp(otp_record.salt, known_otp)
        otp_record.save()

        verify_payload = {
            "email": "VERIFYTEST@example.com",
            "otp": known_otp
        }
        response = self.client.post(self.verify_url, verify_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['code'], 'email_verified')

        user.profile.refresh_from_db()
        self.assertTrue(user.profile.is_verified)

    def test_verify_email_incorrect_otp(self):
        signup_payload = {
            "email": "wrongotp@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')

        verify_payload = {
            "email": "wrongotp@example.com",
            "otp": "000000"
        }
        response = self.client.post(self.verify_url, verify_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'otp_invalid')

    def test_verify_email_expired_otp(self):
        signup_payload = {
            "email": "expiredotp@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="expiredotp@example.com")

        otp_record = EmailOTP.objects.get(user=user)
        otp_record.expires_at = timezone.now() - timedelta(seconds=10)
        known_otp = "123456"
        otp_record.otp_hash = hash_otp(otp_record.salt, known_otp)
        otp_record.save()

        response = self.client.post(self.verify_url, {"email": user.email, "otp": known_otp}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'otp_expired')

    def test_verify_email_attempt_limit_exhausted(self):
        signup_payload = {
            "email": "attemptslimit@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="attemptslimit@example.com")

        for _ in range(3):
            res = self.client.post(self.verify_url, {"email": user.email, "otp": "999999"}, format='json')

        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.data['code'], 'otp_attempts_exhausted')

        otp_record = EmailOTP.objects.get(user=user)
        self.assertTrue(otp_record.is_invalidated)

    def test_verify_email_cannot_replay_used_otp(self):
        signup_payload = {
            "email": "replaytest@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="replaytest@example.com")

        otp_record = EmailOTP.objects.get(user=user)
        known_otp = "123456"
        otp_record.otp_hash = hash_otp(otp_record.salt, known_otp)
        otp_record.save()

        # First verification succeeds
        res1 = self.client.post(self.verify_url, {"email": user.email, "otp": known_otp}, format='json')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)

        # Replay attempt
        res2 = self.client.post(self.verify_url, {"email": user.email, "otp": known_otp}, format='json')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data['code'], 'already_verified')

    # -------------------------------------------------------------------------
    # RESEND TESTS
    # -------------------------------------------------------------------------
    def test_resend_otp_cooldown_rejection(self):
        signup_payload = {
            "email": "cooldown@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')

        # Resend immediately (within 60s)
        res = self.client.post(self.resend_url, {"email": "cooldown@example.com"}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.data['code'], 'resend_cooldown')

    def test_resend_otp_invalidates_otp1(self):
        signup_payload = {
            "email": "invalidatetest@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="invalidatetest@example.com")

        otp1 = EmailOTP.objects.get(user=user)
        known_otp1 = "111111"
        otp1.otp_hash = hash_otp(otp1.salt, known_otp1)

        # Fast forward creation time by 65s to bypass cooldown
        otp1.last_sent_at = timezone.now() - timedelta(seconds=65)
        otp1.save()

        # Trigger resend (issues OTP2)
        res = self.client.post(self.resend_url, {"email": user.email}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        otp1.refresh_from_db()
        self.assertTrue(otp1.is_invalidated)

        # Attempting OTP1 must fail
        res_otp1 = self.client.post(self.verify_url, {"email": user.email, "otp": known_otp1}, format='json')
        self.assertEqual(res_otp1.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res_otp1.data['code'], 'otp_invalid')

        # Setting known OTP2 code and verifying OTP2
        otp2 = EmailOTP.objects.filter(user=user).order_by('-created_at').first()
        known_otp2 = "222222"
        otp2.otp_hash = hash_otp(otp2.salt, known_otp2)
        otp2.save()

        res_otp2 = self.client.post(self.verify_url, {"email": user.email, "otp": known_otp2}, format='json')
        self.assertEqual(res_otp2.status_code, status.HTTP_200_OK)
        self.assertEqual(res_otp2.data['code'], 'email_verified')

    # -------------------------------------------------------------------------
    # LOGIN & JWT TESTS
    # -------------------------------------------------------------------------
    def test_login_unverified_user_rejected(self):
        signup_payload = {
            "email": "unverifiedlogin@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')

        login_payload = {
            "email": "unverifiedlogin@example.com",
            "password": "StrongPassword123!"
        }
        res = self.client.post(self.login_url, login_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data['code'], 'account_unverified')

    def test_login_verified_user_success(self):
        signup_payload = {
            "email": "verifiedlogin@example.com",
            "password": "StrongPassword123!",
            "role": "FACILITATOR"
        }
        self.client.post(self.signup_url, signup_payload, format='json')
        user = User.objects.get(username="verifiedlogin@example.com")
        user.profile.is_verified = True
        user.profile.save()

        login_payload = {
            "email": "VERIFIEDLOGIN@EXAMPLE.COM",
            "password": "StrongPassword123!"
        }
        res = self.client.post(self.login_url, login_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access', res.data)
        self.assertIn('refresh', res.data)

        # Verify refresh token works
        refresh_payload = {"refresh": res.data['refresh']}
        res_ref = self.client.post(self.refresh_url, refresh_payload, format='json')
        self.assertEqual(res_ref.status_code, status.HTTP_200_OK)
        self.assertIn('access', res_ref.data)

    def test_login_incorrect_password(self):
        signup_payload = {
            "email": "wrongpass@example.com",
            "password": "StrongPassword123!",
            "role": "SEEKER"
        }
        self.client.post(self.signup_url, signup_payload, format='json')

        login_payload = {
            "email": "wrongpass@example.com",
            "password": "WrongPassword999!"
        }
        res = self.client.post(self.login_url, login_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data['code'], 'invalid_credentials')

    # -------------------------------------------------------------------------
    # PERMISSION & SECURITY TESTS
    # -------------------------------------------------------------------------
    def test_role_permissions(self):
        seeker_user = User.objects.create_user(username="seeker@example.com", email="seeker@example.com")
        Profile.objects.create(user=seeker_user, role=Role.SEEKER, is_verified=True)

        facilitator_user = User.objects.create_user(username="facilitator@example.com", email="facilitator@example.com")
        Profile.objects.create(user=facilitator_user, role=Role.FACILITATOR, is_verified=True)

        unverified_user = User.objects.create_user(username="unverified@example.com", email="unverified@example.com")
        Profile.objects.create(user=unverified_user, role=Role.SEEKER, is_verified=False)

        req_seeker = self.factory.get('/')
        req_seeker.user = seeker_user

        req_fac = self.factory.get('/')
        req_fac.user = facilitator_user

        req_unverified = self.factory.get('/')
        req_unverified.user = unverified_user

        perm_seeker = IsSeeker()
        perm_fac = IsFacilitator()
        perm_ver = IsVerified()

        self.assertTrue(perm_seeker.has_permission(req_seeker, None))
        self.assertFalse(perm_fac.has_permission(req_seeker, None))

        self.assertTrue(perm_fac.has_permission(req_fac, None))
        self.assertFalse(perm_seeker.has_permission(req_fac, None))

        self.assertFalse(perm_ver.has_permission(req_unverified, None))
        self.assertFalse(perm_seeker.has_permission(req_unverified, None))

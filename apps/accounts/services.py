import secrets
import string
import hashlib
from datetime import timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from decouple import config
from apps.accounts.models import EmailOTP


OTP_EXPIRY_SECONDS = config('OTP_EXPIRY_SECONDS', default=300, cast=int)
OTP_RESEND_COOLDOWN_SECONDS = config('OTP_RESEND_COOLDOWN_SECONDS', default=60, cast=int)
OTP_MAX_ATTEMPTS = config('OTP_MAX_ATTEMPTS', default=3, cast=int)


def generate_otp_code(length=6) -> str:
    return "".join(secrets.choice(string.digits) for _ in range(length))


def hash_otp(salt: str, otp_code: str) -> str:
    data = f"{salt}:{otp_code}".encode('utf-8')
    return hashlib.sha256(data).hexdigest()


from django.db import connection, transaction


def issue_and_send_otp(user) -> None:
    now = timezone.now()

    with transaction.atomic():
        # Check cooldown against the user's latest OTP with row lock
        qs = EmailOTP.objects.filter(user=user).order_by('-created_at')
        if connection.vendor != 'sqlite':
            qs = qs.select_for_update()
        latest_otp = qs.first()
        if latest_otp and (now - latest_otp.last_sent_at).total_seconds() < OTP_RESEND_COOLDOWN_SECONDS:
            remaining_seconds = int(OTP_RESEND_COOLDOWN_SECONDS - (now - latest_otp.last_sent_at).total_seconds())
            raise ValueError(
                f"Please wait {remaining_seconds} seconds before requesting a new OTP.",
                "resend_cooldown"
            )

        # Invalidate all prior unverified OTPs for this user immediately
        EmailOTP.objects.filter(user=user, is_used=False, is_invalidated=False).update(is_invalidated=True)

        # Generate new OTP code and hash
        otp_code = generate_otp_code(6)
        salt = secrets.token_hex(16)
        otp_hash = hash_otp(salt, otp_code)
        expires_at = now + timedelta(seconds=OTP_EXPIRY_SECONDS)

        EmailOTP.objects.create(
            user=user,
            otp_hash=otp_hash,
            salt=salt,
            expires_at=expires_at,
            attempts=0,
            max_attempts=OTP_MAX_ATTEMPTS,
            last_sent_at=now,
            is_used=False,
            is_invalidated=False
        )

    # Dispatch email (console email backend) outside atomic lock
    send_mail(
        subject="Your Event Platform Verification Code",
        message=f"Your 6-digit verification OTP code is: {otp_code}. It will expire in 5 minutes.",
        from_email=config('DEFAULT_FROM_EMAIL', default='noreply@eventplatform.com'),
        recipient_list=[user.email],
        fail_silently=False
    )


def verify_user_otp(user, otp_code_input: str) -> tuple[bool, str, str]:
    """
    Verifies an OTP input code for a user inside an atomic transaction with row locking.
    Returns tuple: (is_success, detail_message, error_code)
    """
    now = timezone.now()
    with transaction.atomic():
        qs = EmailOTP.objects.filter(
            user=user, is_invalidated=False, is_used=False
        ).order_by('-created_at')
        if connection.vendor != 'sqlite':
            qs = qs.select_for_update()
        otp_record = qs.first()


        if not otp_record:
            return False, "Invalid or no active OTP found for this user.", "otp_invalid"

        if otp_record.expires_at < now:
            otp_record.is_invalidated = True
            otp_record.save(update_fields=['is_invalidated'])
            return False, "OTP has expired. Please request a new one.", "otp_expired"

        if otp_record.attempts >= otp_record.max_attempts:
            otp_record.is_invalidated = True
            otp_record.save(update_fields=['is_invalidated'])
            return False, "Maximum OTP verification attempts exhausted. Please request a new OTP.", "otp_attempts_exhausted"

        # Compare hash safely
        input_hash = hash_otp(otp_record.salt, otp_code_input)
        if not secrets.compare_digest(otp_record.otp_hash, input_hash):
            otp_record.attempts += 1
            if otp_record.attempts >= otp_record.max_attempts:
                otp_record.is_invalidated = True
                otp_record.save(update_fields=['attempts', 'is_invalidated'])
                return False, "Maximum OTP verification attempts exhausted. Please request a new OTP.", "otp_attempts_exhausted"
            else:
                otp_record.save(update_fields=['attempts'])
                return False, "Invalid OTP code provided.", "otp_invalid"

        # Successful verification
        otp_record.attempts += 1
        otp_record.is_used = True
        otp_record.save(update_fields=['attempts', 'is_used'])

        profile = user.profile
        profile.is_verified = True
        profile.save(update_fields=['is_verified'])

        return True, "Email verified successfully.", "email_verified"


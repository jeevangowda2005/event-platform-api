from django.db import models
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _


class Role(models.TextChoices):
    SEEKER = 'SEEKER', _('Seeker')
    FACILITATOR = 'FACILITATOR', _('Facilitator')


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=Role.choices)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'accounts_profile'
        indexes = [
            models.Index(fields=['is_verified', 'role']),
        ]

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class EmailOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='otps')
    otp_hash = models.CharField(max_length=128)
    salt = models.CharField(max_length=32)
    expires_at = models.DateTimeField()
    attempts = models.IntegerField(default=0)
    max_attempts = models.IntegerField(default=3)
    last_sent_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    is_invalidated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_email_otp'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_used', 'is_invalidated']),
        ]

    def __str__(self):
        return f"OTP for {self.user.username} (used={self.is_used}, invalidated={self.is_invalidated})"

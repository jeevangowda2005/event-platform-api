from django.db import models
from django.contrib.auth.models import User
from django.db.models import Q, F
from django.utils.translation import gettext_lazy as _


class Event(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField()
    language = models.CharField(max_length=50)
    location = models.CharField(max_length=255)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.IntegerField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_events')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'events_event'
        ordering = ['starts_at', 'id']
        constraints = [
            models.CheckConstraint(
                check=Q(ends_at__gt=F('starts_at')),
                name='event_ends_after_starts'
            ),
            models.CheckConstraint(
                check=Q(capacity__isnull=True) | Q(capacity__gt=0),
                name='event_capacity_positive_or_null'
            ),
        ]
        indexes = [
            models.Index(fields=['starts_at', 'id']),
            models.Index(fields=['location']),
            models.Index(fields=['language']),
            models.Index(fields=['created_by']),
        ]

    def __str__(self):
        return f"{self.title} ({self.location})"


class EnrollmentStatus(models.TextChoices):
    ENROLLED = 'ENROLLED', _('Enrolled')
    CANCELED = 'CANCELED', _('Canceled')


class Enrollment(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='enrollments')
    seeker = models.ForeignKey(User, on_delete=models.CASCADE, related_name='enrollments')
    status = models.CharField(max_length=20, choices=EnrollmentStatus.choices, default=EnrollmentStatus.ENROLLED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'events_enrollment'
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'seeker'],
                name='unique_event_seeker_enrollment'
            ),
        ]
        indexes = [
            models.Index(fields=['event', 'status']),
            models.Index(fields=['seeker', 'status', 'created_at']),
        ]

    def __str__(self):
        return f"{self.seeker.username} -> {self.event.title} ({self.status})"

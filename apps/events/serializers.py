from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from django.utils import timezone
from apps.events.models import Event, Enrollment, EnrollmentStatus


class EventSerializer(serializers.ModelSerializer):
    created_by_email = serializers.EmailField(source='created_by.email', read_only=True)
    active_enrollments_count = serializers.SerializerMethodField()
    available_seats_count = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id',
            'title',
            'description',
            'language',
            'location',
            'starts_at',
            'ends_at',
            'capacity',
            'created_by_email',
            'active_enrollments_count',
            'available_seats_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_by_email', 'created_at', 'updated_at']

    def get_active_enrollments_count(self, obj) -> int:
        if hasattr(obj, 'active_enrollments_cnt'):
            return obj.active_enrollments_cnt
        return obj.enrollments.filter(status=EnrollmentStatus.ENROLLED).count()


    def get_available_seats_count(self, obj):
        if obj.capacity is None:
            return None
        active_count = self.get_active_enrollments_count(obj)
        return max(0, obj.capacity - active_count)

    def validate_capacity(self, value):
        if value is not None and value <= 0:
            raise ValidationError("Capacity must be a positive integer or null.", code="invalid_capacity")
        return value

    def validate(self, attrs):
        starts_at = attrs.get('starts_at', getattr(self.instance, 'starts_at', None))
        ends_at = attrs.get('ends_at', getattr(self.instance, 'ends_at', None))

        if starts_at and ends_at and ends_at <= starts_at:
            raise ValidationError({"ends_at": ["Event end time must be strictly after start time."]}, code="invalid_dates")

        return attrs


class EnrollmentSerializer(serializers.ModelSerializer):
    event_id = serializers.IntegerField(source='event.id', read_only=True)
    event_title = serializers.CharField(source='event.title', read_only=True)
    seeker_email = serializers.EmailField(source='seeker.email', read_only=True)
    starts_at = serializers.DateTimeField(source='event.starts_at', read_only=True)
    ends_at = serializers.DateTimeField(source='event.ends_at', read_only=True)
    location = serializers.CharField(source='event.location', read_only=True)

    class Meta:
        model = Enrollment
        fields = [
            'id',
            'event_id',
            'event_title',
            'seeker_email',
            'status',
            'starts_at',
            'ends_at',
            'location',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'event_id', 'event_title', 'seeker_email', 'status', 'starts_at', 'ends_at', 'location', 'created_at', 'updated_at']

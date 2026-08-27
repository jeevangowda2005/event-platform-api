from rest_framework import status, generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, PermissionDenied, NotFound
from django.db import models, transaction
from django.db.models import Q, Count
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.permissions import IsVerified, IsSeeker, IsFacilitator
from apps.events.permissions import IsEventOwner
from apps.events.models import Event, Enrollment, EnrollmentStatus
from apps.events.serializers import EventSerializer, EnrollmentSerializer
from apps.common.pagination import StandardPageNumberPagination


class EventListCreateView(generics.ListCreateAPIView):
    serializer_class = EventSerializer
    pagination_class = StandardPageNumberPagination

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsFacilitator()]
        return [IsVerified()]


    def get_queryset(self):
        queryset = Event.objects.select_related('created_by').annotate(
            active_enrollments_cnt=Count('enrollments', filter=Q(enrollments__status=EnrollmentStatus.ENROLLED))
        ).order_by('starts_at', 'id')
        params = self.request.query_params

        # Filter: Search query in title or description
        q = params.get('q')
        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))

        # Filter: Location
        location = params.get('location')
        if location:
            queryset = queryset.filter(location__icontains=location)

        # Filter: Language
        language = params.get('language')
        if language:
            queryset = queryset.filter(language__icontains=language)

        # Filter: Date range
        starts_after = params.get('starts_after')
        if starts_after:
            dt_after = parse_datetime(starts_after)
            if dt_after:
                queryset = queryset.filter(starts_at__gte=dt_after)

        starts_before = params.get('starts_before')
        if starts_before:
            dt_before = parse_datetime(starts_before)
            if dt_before:
                queryset = queryset.filter(starts_at__lte=dt_before)

        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class MyEventsView(generics.ListAPIView):
    permission_classes = [IsFacilitator]
    serializer_class = EventSerializer
    pagination_class = StandardPageNumberPagination

    def get_queryset(self):
        return Event.objects.filter(created_by=self.request.user).select_related('created_by').annotate(
            active_enrollments_cnt=Count('enrollments', filter=Q(enrollments__status=EnrollmentStatus.ENROLLED))
        ).order_by('starts_at', 'id')



class EventDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Event.objects.all()
    serializer_class = EventSerializer

    def get_permissions(self):
        if self.request.method in ['PUT', 'PATCH', 'DELETE']:
            return [IsFacilitator(), IsEventOwner()]
        return [IsVerified()]


from django.db import connection


class EnrollView(APIView):
    permission_classes = [IsSeeker]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            try:
                event_qs = Event.objects
                if connection.vendor != 'sqlite':
                    event_qs = event_qs.select_for_update()
                event = event_qs.get(pk=pk)
            except Event.DoesNotExist:
                return Response({"detail": "Event not found.", "code": "not_found"}, status=status.HTTP_404_NOT_FOUND)

            # 1. Inspect existing enrollment record for seeker & event
            existing = Enrollment.objects.filter(event=event, seeker=request.user).first()
            if existing and existing.status == EnrollmentStatus.ENROLLED:
                return Response(
                    {"detail": "You are already enrolled in this event.", "code": "already_enrolled"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # 2. Check event timing
            if event.ends_at < timezone.now():
                return Response(
                    {"detail": "Cannot enroll in an event that has already ended.", "code": "event_ended"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # 3. Check capacity if capacity is not NULL
            if event.capacity is not None:
                active_count = Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count()
                if active_count >= event.capacity:
                    return Response(
                        {"detail": "This event has reached maximum capacity.", "code": "event_full"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            # 4. Create or reactivate enrollment from CANCELED to ENROLLED
            if existing:
                existing.status = EnrollmentStatus.ENROLLED
                existing.save(update_fields=['status', 'updated_at'])
            else:
                Enrollment.objects.create(event=event, seeker=request.user, status=EnrollmentStatus.ENROLLED)

        return Response(
            {"detail": "Enrolled successfully.", "code": "enrolled"},
            status=status.HTTP_200_OK
        )


class CancelEnrollmentView(APIView):
    permission_classes = [IsSeeker]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            try:
                event_qs = Event.objects
                if connection.vendor != 'sqlite':
                    event_qs = event_qs.select_for_update()
                event = event_qs.get(pk=pk)
            except Event.DoesNotExist:
                return Response({"detail": "Event not found.", "code": "not_found"}, status=status.HTTP_404_NOT_FOUND)

            enrollment = Enrollment.objects.filter(event=event, seeker=request.user).first()
            if not enrollment or enrollment.status == EnrollmentStatus.CANCELED:
                return Response(
                    {"detail": "You do not have an active enrollment for this event.", "code": "not_enrolled"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            enrollment.status = EnrollmentStatus.CANCELED
            enrollment.save(update_fields=['status', 'updated_at'])

        return Response(
            {"detail": "Enrollment canceled successfully.", "code": "enrollment_canceled"},
            status=status.HTTP_200_OK
        )



class MyEnrollmentsView(generics.ListAPIView):
    permission_classes = [IsSeeker]
    serializer_class = EnrollmentSerializer
    pagination_class = StandardPageNumberPagination

    def get_queryset(self):
        queryset = Enrollment.objects.filter(seeker=self.request.user)
        status_param = self.request.query_params.get('status')
        now = timezone.now()

        if status_param == 'ENROLLED':
            queryset = queryset.filter(status=EnrollmentStatus.ENROLLED)
        elif status_param == 'CANCELED':
            queryset = queryset.filter(status=EnrollmentStatus.CANCELED)
        elif status_param == 'upcoming':
            queryset = queryset.filter(status=EnrollmentStatus.ENROLLED, event__starts_at__gte=now)
        elif status_param == 'past':
            queryset = queryset.filter(status=EnrollmentStatus.ENROLLED, event__ends_at__lt=now)

        return queryset.order_by('-created_at')

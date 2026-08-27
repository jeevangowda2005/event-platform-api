from django.urls import path
from apps.events.views import (
    EventListCreateView,
    MyEventsView,
    EventDetailView,
    EnrollView,
    CancelEnrollmentView,
    MyEnrollmentsView
)

urlpatterns = [
    path('', EventListCreateView.as_view(), name='event-list-create'),
    path('my-events/', MyEventsView.as_view(), name='my-events'),
    path('my-enrollments/', MyEnrollmentsView.as_view(), name='my-enrollments'),
    path('<int:pk>/', EventDetailView.as_view(), name='event-detail'),
    path('<int:pk>/enroll/', EnrollView.as_view(), name='event-enroll'),
    path('<int:pk>/cancel/', CancelEnrollmentView.as_view(), name='event-cancel'),
]

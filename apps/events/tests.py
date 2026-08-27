from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from django.utils import timezone
from django.contrib.auth.models import User
from django.db import connection, connections
from rest_framework.test import APITestCase
from rest_framework import status
from apps.accounts.models import Profile, Role
from apps.events.models import Event, Enrollment, EnrollmentStatus


class EventManagementAndEnrollmentTests(APITestCase):

    def setUp(self):
        # Create Facilitator
        self.facilitator = User.objects.create_user(username="fac1@example.com", email="fac1@example.com", password="Password123!")
        Profile.objects.create(user=self.facilitator, role=Role.FACILITATOR, is_verified=True)

        self.facilitator2 = User.objects.create_user(username="fac2@example.com", email="fac2@example.com", password="Password123!")
        Profile.objects.create(user=self.facilitator2, role=Role.FACILITATOR, is_verified=True)

        # Create Seekers
        self.seeker1 = User.objects.create_user(username="seeker1@example.com", email="seeker1@example.com", password="Password123!")
        Profile.objects.create(user=self.seeker1, role=Role.SEEKER, is_verified=True)

        self.seeker2 = User.objects.create_user(username="seeker2@example.com", email="seeker2@example.com", password="Password123!")
        Profile.objects.create(user=self.seeker2, role=Role.SEEKER, is_verified=True)

        # Base event parameters
        self.now = timezone.now()
        self.starts_at = self.now + timedelta(days=1)
        self.ends_at = self.now + timedelta(days=1, hours=2)

    # -------------------------------------------------------------------------
    # FACILITATOR CRUD TESTS
    # -------------------------------------------------------------------------
    def test_facilitator_can_create_event(self):
        self.client.force_authenticate(user=self.facilitator)
        payload = {
            "title": "Python Workshop",
            "description": "Learn Django and DRF",
            "language": "English",
            "location": "New York",
            "starts_at": self.starts_at.isoformat(),
            "ends_at": self.ends_at.isoformat(),
            "capacity": 10
        }
        res = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['title'], "Python Workshop")
        self.assertEqual(res.data['created_by_email'], "fac1@example.com")
        self.assertEqual(res.data['active_enrollments_count'], 0)
        self.assertEqual(res.data['available_seats_count'], 10)

    def test_seeker_cannot_create_event(self):
        self.client.force_authenticate(user=self.seeker1)
        payload = {
            "title": "Unauthorized Event",
            "description": "Seeker should fail",
            "language": "English",
            "location": "Online",
            "starts_at": self.starts_at.isoformat(),
            "ends_at": self.ends_at.isoformat(),
            "capacity": 5
        }
        res = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_event_capacity_zero_rejected(self):
        self.client.force_authenticate(user=self.facilitator)
        payload = {
            "title": "Invalid Capacity Event",
            "description": "Zero capacity",
            "language": "English",
            "location": "Online",
            "starts_at": self.starts_at.isoformat(),
            "ends_at": self.ends_at.isoformat(),
            "capacity": 0
        }
        res = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.data['code'], 'invalid_capacity')

    def test_event_invalid_dates_rejected(self):
        self.client.force_authenticate(user=self.facilitator)
        payload = {
            "title": "Invalid Dates Event",
            "description": "End before start",
            "language": "English",
            "location": "Online",
            "starts_at": self.ends_at.isoformat(),
            "ends_at": self.starts_at.isoformat(),
            "capacity": 10
        }
        res = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res.data['code'], 'invalid_dates')

    def test_facilitator_cannot_update_others_event(self):
        event = Event.objects.create(
            title="Facilitator 1 Event",
            description="Original Description",
            language="English",
            location="Chicago",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=15,
            created_by=self.facilitator
        )
        self.client.force_authenticate(user=self.facilitator2)
        res = self.client.patch(f'/api/events/{event.id}/', {"title": "Hacked Title"}, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    # -------------------------------------------------------------------------
    # SEEKER SEARCH & DISCOVERY TESTS
    # -------------------------------------------------------------------------
    def test_seeker_search_filters_and_ordering(self):
        e1 = Event.objects.create(
            title="Django Advanced Deep Dive",
            description="Backend Engineering",
            language="English",
            location="San Francisco",
            starts_at=self.now + timedelta(days=2),
            ends_at=self.now + timedelta(days=2, hours=3),
            capacity=20,
            created_by=self.facilitator
        )
        e2 = Event.objects.create(
            title="React Native Workshop",
            description="Frontend Mobile",
            language="Spanish",
            location="Madrid",
            starts_at=self.now + timedelta(days=1),
            ends_at=self.now + timedelta(days=1, hours=2),
            capacity=15,
            created_by=self.facilitator
        )

        self.client.force_authenticate(user=self.seeker1)

        # Search by q (title)
        res_q = self.client.get('/api/events/?q=Django')
        self.assertEqual(res_q.status_code, status.HTTP_200_OK)
        self.assertEqual(res_q.data['count'], 1)
        self.assertEqual(res_q.data['results'][0]['title'], "Django Advanced Deep Dive")

        # Search by location
        res_loc = self.client.get('/api/events/?location=Madrid')
        self.assertEqual(res_loc.status_code, status.HTTP_200_OK)
        self.assertEqual(res_loc.data['count'], 1)
        self.assertEqual(res_loc.data['results'][0]['title'], "React Native Workshop")

        # Upcoming-first ordering check (e2 starts on day 1, e1 starts on day 2)
        res_all = self.client.get('/api/events/')
        self.assertEqual(res_all.data['count'], 2)
        self.assertEqual(res_all.data['results'][0]['id'], e2.id)
        self.assertEqual(res_all.data['results'][1]['id'], e1.id)

    # -------------------------------------------------------------------------
    # ENROLLMENT & CANCELLATION LIFECYCLE TESTS
    # -------------------------------------------------------------------------
    def test_seeker_enroll_cancel_reenroll_lifecycle(self):
        event = Event.objects.create(
            title="Lifecycle Event",
            description="Testing enroll cancel re-enroll",
            language="English",
            location="Seattle",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=1,
            created_by=self.facilitator
        )

        self.client.force_authenticate(user=self.seeker1)

        # 1. Enroll Seeker 1
        res1 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['code'], 'enrolled')
        self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 1)

        # Duplicate enrollment attempt rejected
        res_dup = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res_dup.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res_dup.data['code'], 'already_enrolled')

        # Seeker 2 enrollment fails (capacity full)
        self.client.force_authenticate(user=self.seeker2)
        res2 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res2.data['code'], 'event_full')

        # 2. Cancel Seeker 1
        self.client.force_authenticate(user=self.seeker1)
        res_cancel = self.client.post(f'/api/events/{event.id}/cancel/')
        self.assertEqual(res_cancel.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cancel.data['code'], 'enrollment_canceled')
        self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 0)

        # Seeker 2 can now enroll
        self.client.force_authenticate(user=self.seeker2)
        res2_ok = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res2_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(res2_ok.data['code'], 'enrolled')

        # Seeker 1 re-enrolls when full -> fails
        self.client.force_authenticate(user=self.seeker1)
        res1_full = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res1_full.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res1_full.data['code'], 'event_full')

        # Confirm exact 1 Enrollment row exists for Seeker 1
        self.assertEqual(Enrollment.objects.filter(event=event, seeker=self.seeker1).count(), 1)

    def test_unlimited_capacity_event_enrollment(self):
        event = Event.objects.create(
            title="Unlimited Event",
            description="No capacity limit",
            language="English",
            location="Online",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=None,
            created_by=self.facilitator
        )

        self.client.force_authenticate(user=self.seeker1)
        res1 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.seeker2)
        res2 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res2.status_code, status.HTTP_200_OK)

        self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 2)

    # -------------------------------------------------------------------------
    # CONCURRENCY ENROLLMENT TEST
    # -------------------------------------------------------------------------
    def test_concurrent_enrollment_capacity_limit(self):
        # Create event with capacity = 1
        event = Event.objects.create(
            title="High Contention Workshop",
            description="Only 1 seat available",
            language="English",
            location="Boston",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=1,
            created_by=self.facilitator
        )

        if connection.vendor == 'sqlite':
            # SQLite locks the entire database file during concurrent writes across threads.
            # Perform sequential boundary verification on SQLite and reserve multi-threaded row locking test for PostgreSQL.
            self.client.force_authenticate(user=self.seeker1)
            res1 = self.client.post(f'/api/events/{event.id}/enroll/')
            self.assertEqual(res1.status_code, status.HTTP_200_OK)

            self.client.force_authenticate(user=self.seeker2)
            res2 = self.client.post(f'/api/events/{event.id}/enroll/')
            self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(res2.data['code'], 'event_full')
            self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 1)
            return

        # Create 5 concurrent Seekers for PostgreSQL real row locking verification
        seekers = []
        for i in range(5):
            s = User.objects.create_user(username=f"conc_seeker_{i}@example.com", email=f"conc_seeker_{i}@example.com", password="Password123!")
            Profile.objects.create(user=s, role=Role.SEEKER, is_verified=True)
            seekers.append(s)

        def attempt_enrollment(seeker_user):
            connections.close_all()
            from rest_framework.test import APIClient
            c = APIClient()
            c.force_authenticate(user=seeker_user)
            response = c.post(f'/api/events/{event.id}/enroll/')
            return response.status_code, response.data.get('code')

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(attempt_enrollment, seeker) for seeker in seekers]
            results = [f.result() for f in futures]

        success_count = sum(1 for status_code, _ in results if status_code == 200)
        full_count = sum(1 for status_code, code in results if status_code == 400 and code == 'event_full')

        self.assertEqual(success_count, 1)
        self.assertEqual(full_count, 4)

        active_db_count = Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count()
        self.assertEqual(active_db_count, 1)

    def test_concurrent_enrollment_capacity_10_with_9_active_enrollments(self):
        if connection.vendor != 'postgresql':
            self.skipTest("Multi-threaded select_for_update row locking test requires a PostgreSQL database engine; skipped under SQLite.")

        # Create event with capacity = 10
        event = Event.objects.create(
            title="Capacity 10 Contention Event",
            description="Testing 9 active enrollments + 5 concurrent seekers",
            language="English",
            location="New York",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=10,
            created_by=self.facilitator
        )

        # Create 9 initial active enrollments for 9 different seekers
        for i in range(9):
            s = User.objects.create_user(username=f"initial_seeker_{i}@example.com", email=f"initial_seeker_{i}@example.com", password="Password123!")
            Profile.objects.create(user=s, role=Role.SEEKER, is_verified=True)
            Enrollment.objects.create(event=event, seeker=s, status=EnrollmentStatus.ENROLLED)

        self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 9)

        # Create 5 additional different seekers
        new_seekers = []
        for i in range(5):
            s = User.objects.create_user(username=f"new_seeker_{i}@example.com", email=f"new_seeker_{i}@example.com", password="Password123!")
            Profile.objects.create(user=s, role=Role.SEEKER, is_verified=True)
            new_seekers.append(s)

        def attempt_enrollment(seeker_user):
            connections.close_all()
            from rest_framework.test import APIClient
            c = APIClient()
            c.force_authenticate(user=seeker_user)
            response = c.post(f'/api/events/{event.id}/enroll/')
            return response.status_code, response.data.get('code')

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(attempt_enrollment, seeker) for seeker in new_seekers]
            results = [f.result() for f in futures]

        success_count = sum(1 for status_code, _ in results if status_code == 200)
        full_count = sum(1 for status_code, code in results if status_code == 400 and code == 'event_full')

        # Exactly 1 of the 5 new enrollment attempts succeeds
        self.assertEqual(success_count, 1)
        # Exactly 4 fail because the event is full
        self.assertEqual(full_count, 4)

        # Final active enrollment count MUST BE exactly 10 (NEVER exceeds 10)
        final_active_count = Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count()
        self.assertEqual(final_active_count, 10)

        # Total enrollment records for this event = 14 (9 initial + 5 attempts, no duplicate rows)
        self.assertEqual(Enrollment.objects.filter(event=event).count(), 14)

    def test_concurrent_same_seeker_enrollment(self):
        if connection.vendor != 'postgresql':
            self.skipTest("Multi-threaded select_for_update row locking test requires a PostgreSQL database engine; skipped under SQLite.")

        event = Event.objects.create(
            title="Single Seeker Race Event",
            description="Testing same seeker concurrent enrollment",
            language="English",
            location="Chicago",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=5,
            created_by=self.facilitator
        )

        same_seeker = User.objects.create_user(username="sameseeker@example.com", email="sameseeker@example.com", password="Password123!")
        Profile.objects.create(user=same_seeker, role=Role.SEEKER, is_verified=True)

        def attempt_enrollment():
            connections.close_all()
            from rest_framework.test import APIClient
            c = APIClient()
            c.force_authenticate(user=same_seeker)
            response = c.post(f'/api/events/{event.id}/enroll/')
            return response.status_code, response.data.get('code')

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(attempt_enrollment)
            f2 = executor.submit(attempt_enrollment)
            results = [f1.result(), f2.result()]

        status_codes = [r[0] for r in results]
        codes = [r[1] for r in results]

        # Exactly 1 success, 1 rejection or already_enrolled
        self.assertIn(200, status_codes)

        # Final DB check: Exactly ONE Enrollment record for (event, same_seeker)
        seeker_enrollments = Enrollment.objects.filter(event=event, seeker=same_seeker)
        self.assertEqual(seeker_enrollments.count(), 1)
        self.assertEqual(seeker_enrollments.first().status, EnrollmentStatus.ENROLLED)



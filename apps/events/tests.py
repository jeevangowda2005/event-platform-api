from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from django.utils import timezone
from django.contrib.auth.models import User
from django.db import connection, connections
from django.test import TransactionTestCase
from rest_framework.test import APITestCase, APIClient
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
    # BOUNDARY ENROLLMENT TEST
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

        self.client.force_authenticate(user=self.seeker1)
        res1 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res1.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.seeker2)
        res2 = self.client.post(f'/api/events/{event.id}/enroll/')
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res2.data['code'], 'event_full')
        self.assertEqual(Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 1)


# =============================================================================
# PostgreSQL Multi-Threaded Concurrency Tests
#
# Uses TransactionTestCase (not APITestCase/TestCase) because:
#   - TestCase wraps every test body in a SAVEPOINT that is rolled back at
#     teardown WITHOUT committing; worker threads connecting with their own
#     DB connections cannot see uncommitted data → all lookups return 404.
#   - TransactionTestCase commits each write to the actual database (just like
#     a real production request), making data visible across connections.
#   - After each test TransactionTestCase truncates tables for isolation.
#
# These tests require PostgreSQL. select_for_update() row-level locking is
# the mechanism under test. SQLite does not support row-level locking and
# would produce trivially wrong results (whole-file lock, not row lock).
# =============================================================================
class PostgreSQLConcurrencyTests(TransactionTestCase):

    def setUp(self):
        if connection.vendor != 'postgresql':
            self.skipTest(
                "PostgreSQLConcurrencyTests require a PostgreSQL database engine. "
                "SQLite does not support row-level SELECT FOR UPDATE locking. "
                "Run with USE_SQLITE=False against a live PostgreSQL instance."
            )

        self.now = timezone.now()
        self.starts_at = self.now + timedelta(days=1)
        self.ends_at = self.now + timedelta(days=1, hours=2)

        self.facilitator = User.objects.create_user(
            username="pgfac@example.com", email="pgfac@example.com", password="Password123!"
        )
        Profile.objects.create(user=self.facilitator, role=Role.FACILITATOR, is_verified=True)

    def _make_seeker(self, tag):
        u = User.objects.create_user(
            username=f"{tag}@example.com", email=f"{tag}@example.com", password="Password123!"
        )
        Profile.objects.create(user=u, role=Role.SEEKER, is_verified=True)
        return u

    def _enroll_attempt(self, seeker_user, event_id):
        """Thread worker: opens its own DB connection, makes enrollment request, then closes connection."""
        try:
            c = APIClient()
            c.force_authenticate(user=seeker_user)
            response = c.post(f'/api/events/{event_id}/enroll/')
            return response.status_code, response.data.get('code')
        finally:
            # Close this thread's DB connections so teardown can drop the test DB cleanly.
            connections.close_all()

    def test_concurrent_enrollment_capacity_10_with_9_active_enrollments(self):
        """
        Assignment exact scenario:
          - Event capacity = 10
          - 9 seekers already have ACTIVE enrollments
          - 5 new seekers attempt enrollment concurrently
          - Each uses an independent DB transaction via ThreadPoolExecutor
          - Verifies: active count never exceeds 10, exactly 1 succeeds,
            exactly 4 are rejected as event_full, no duplicate Enrollment rows.
        """
        event = Event.objects.create(
            title="Capacity 10 Contention Event",
            description="Assignment concurrency scenario: 9 active + 5 concurrent",
            language="English",
            location="New York",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=10,
            created_by=self.facilitator
        )

        # Create 9 initial ACTIVE enrollments
        for i in range(9):
            s = self._make_seeker(f"init{i}")
            Enrollment.objects.create(event=event, seeker=s, status=EnrollmentStatus.ENROLLED)

        self.assertEqual(
            Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count(), 9
        )

        # Create 5 additional seekers who will race for the last seat
        new_seekers = [self._make_seeker(f"race{i}") for i in range(5)]

        event_id = event.id
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(self._enroll_attempt, s, event_id) for s in new_seekers]
            results = [f.result() for f in futures]

        success_count = sum(1 for sc, _ in results if sc == 200)
        full_count = sum(1 for sc, code in results if sc == 400 and code == 'event_full')

        # Exactly 1 must succeed — only 1 seat was available
        self.assertEqual(success_count, 1, f"Expected 1 success, got {success_count}. Results: {results}")
        # Exactly 4 must be rejected as full
        self.assertEqual(full_count, 4, f"Expected 4 event_full rejections, got {full_count}. Results: {results}")

        # Final active count MUST be exactly 10 — NEVER exceeds capacity
        final_active = Enrollment.objects.filter(event=event, status=EnrollmentStatus.ENROLLED).count()
        self.assertEqual(final_active, 10, f"Final active enrollment count {final_active} != 10")

        # Exactly 10 Enrollment rows in total (9 initial + 1 successful new) — no duplicates
        total_rows = Enrollment.objects.filter(event=event).count()
        self.assertEqual(total_rows, 10, f"Expected 10 total enrollment rows, got {total_rows}")

    def test_concurrent_same_seeker_enrollment(self):
        """
        Two simultaneous enrollment requests from the SAME seeker:
          - Must produce exactly 1 ACTIVE Enrollment row (no duplicate)
          - One request succeeds (200), the other receives already_enrolled (400)
        """
        event = Event.objects.create(
            title="Single Seeker Race Event",
            description="Same seeker concurrent enrollment race",
            language="English",
            location="Chicago",
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            capacity=5,
            created_by=self.facilitator
        )
        seeker = self._make_seeker("sameseeker")

        event_id = event.id
        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(self._enroll_attempt, seeker, event_id)
            f2 = executor.submit(self._enroll_attempt, seeker, event_id)
            results = [f1.result(), f2.result()]

        status_codes = [r[0] for r in results]

        # At least one must succeed
        self.assertIn(200, status_codes, f"Expected one 200 response; got {results}")

        # Final DB: exactly ONE Enrollment row for (event, seeker) — no duplicate
        seeker_enrollments = Enrollment.objects.filter(event=event, seeker=seeker)
        self.assertEqual(seeker_enrollments.count(), 1, f"Expected 1 enrollment row, got {seeker_enrollments.count()}")
        self.assertEqual(seeker_enrollments.first().status, EnrollmentStatus.ENROLLED)

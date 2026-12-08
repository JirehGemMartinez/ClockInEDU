
import json
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Attendance,
    DailyLog,
    InternshipPlacement,
    Organization,
    UserProfile,
)


class APIIntegrationTests(TestCase):
    """HTTP-level tests for the OJT attendance and progress APIs."""

    password = "OJT_API_TestPassword_2026!"

    def setUp(self):
        self.student = self.create_user("api_student", "student")
        self.mentor = self.create_user("api_mentor", "industry_mentor")
        self.adviser = self.create_user("api_adviser", "faculty_adviser")
        self.admin = self.create_user("api_admin", "system_admin")
        self.other_student = self.create_user("other_student", "student")
        self.other_mentor = self.create_user("other_mentor", "industry_mentor")

        self.organization = Organization.objects.create(
            name="API Integration Test Organization"
        )

        self.placement = self.create_placement(
            student=self.student,
            mentor=self.mentor,
            adviser=self.adviser,
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            mentor=self.other_mentor,
            adviser=self.adviser,
        )

    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            password=self.password,
        )

        UserProfile.objects.create(
            user=user,
            role=role,
        )

        return user

    def create_placement(self, *, student, mentor, adviser):
        today = timezone.localdate()

        return InternshipPlacement.objects.create(
            student=student,
            organization=self.organization,
            industry_mentor=mentor,
            faculty_adviser=adviser,
            required_hours="120.00",
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=30),
            status="active",
        )

    def post_json(self, route_name, data, **kwargs):
        return self.client.post(
            reverse(route_name, kwargs=kwargs),
            data=json.dumps(data),
            content_type="application/json",
        )

    def create_attendance(
        self,
        *,
        placement=None,
        work_date=None,
        hours=8,
        status="pending",
        completed=True,
    ):
        placement = placement or self.placement

        work_date = work_date or (
            timezone.localdate() - timedelta(days=1)
        )

        clock_in = timezone.make_aware(
            datetime.combine(work_date, time(8, 0))
        )

        clock_out = (
            clock_in + timedelta(hours=hours)
            if completed else None
        )

        return Attendance.objects.create(
            placement=placement,
            work_date=work_date,
            clock_in=clock_in,
            clock_out=clock_out,
            status=status,
        )

    def create_daily_log(self, attendance, *, status="pending"):
        return DailyLog.objects.create(
            attendance=attendance,
            placement=attendance.placement,
            work_date=attendance.work_date,
            task_description=(
                "Completed assigned workplace activities and documentation."
            ),
            status=status,
        )

    # ========================================================
    # STUDENT ATTENDANCE ENDPOINTS
    # ========================================================

    def test_student_can_clock_in_through_api(self):
        self.client.force_login(self.student)

        response = self.post_json(
            "api_attendance_clock_in",
            {"placement_id": self.placement.pk},
        )

        self.assertEqual(response.status_code, 201)

        body = response.json()

        self.assertTrue(body["success"])
        self.assertEqual(body["result"]["status"], "pending")
        self.assertIsNotNone(body["result"]["clock_in"])

        self.assertEqual(
            Attendance.objects.filter(
                placement=self.placement
            ).count(),
            1,
        )

    def test_duplicate_clock_in_is_rejected(self):
        self.client.force_login(self.student)

        payload = {
            "placement_id": self.placement.pk,
        }

        first_response = self.post_json(
            "api_attendance_clock_in",
            payload,
        )

        second_response = self.post_json(
            "api_attendance_clock_in",
            payload,
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 409)

        self.assertEqual(
            Attendance.objects.filter(
                placement=self.placement
            ).count(),
            1,
        )

    def test_clock_in_requires_authentication(self):
        response = self.post_json(
            "api_attendance_clock_in",
            {
                "placement_id": self.placement.pk,
            },
        )

        self.assertEqual(response.status_code, 401)

    def test_non_student_cannot_clock_in(self):
        self.client.force_login(self.mentor)

        response = self.post_json(
            "api_attendance_clock_in",
            {
                "placement_id": self.placement.pk,
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_student_can_clock_out_through_api(self):
        now = timezone.now()

        attendance = Attendance.objects.create(
            placement=self.placement,
            work_date=timezone.localdate(now),
            clock_in=now - timedelta(minutes=45),
            status="pending",
        )

        self.client.force_login(self.student)

        response = self.post_json(
            "api_attendance_clock_out",
            {},
            record_id=attendance.pk,
        )

        attendance.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(attendance.clock_out)

        self.assertGreater(
            attendance.clock_out,
            attendance.clock_in,
        )

        self.assertEqual(attendance.status, "pending")

    def test_duplicate_clock_out_is_rejected(self):
        attendance = self.create_attendance()

        self.client.force_login(self.student)

        response = self.post_json(
            "api_attendance_clock_out",
            {},
            record_id=attendance.pk,
        )

        self.assertEqual(response.status_code, 409)

    # ========================================================
    # STUDENT DAILY LOG ENDPOINT
    # ========================================================

    def test_student_can_submit_daily_log_through_api(self):
        attendance = self.create_attendance()

        self.client.force_login(self.student)

        response = self.post_json(
            "api_daily_log_list",
            {
                "attendance_id": attendance.pk,
                "task_description": "Assisted with assigned project tasks.",
            },
        )

        self.assertEqual(response.status_code, 201)

        body = response.json()

        self.assertTrue(body["success"])
        self.assertEqual(body["result"]["status"], "pending")

        self.assertTrue(
            DailyLog.objects.filter(
                attendance=attendance
            ).exists()
        )

    def test_daily_log_requires_completed_attendance(self):
        attendance = self.create_attendance(
            completed=False,
        )

        self.client.force_login(self.student)

        response = self.post_json(
            "api_daily_log_list",
            {
                "attendance_id": attendance.pk,
                "task_description": "Work activity description.",
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            DailyLog.objects.filter(
                attendance=attendance
            ).exists()
        )

    def test_duplicate_daily_log_submission_is_rejected(self):
        attendance = self.create_attendance()

        self.client.force_login(self.student)

        payload = {
            "attendance_id": attendance.pk,
            "task_description": "Work activity description.",
        }

        first_response = self.post_json(
            "api_daily_log_list",
            payload,
        )

        second_response = self.post_json(
            "api_daily_log_list",
            payload,
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 409)

    def test_student_cannot_submit_log_for_another_students_attendance(self):
        attendance = self.create_attendance(
            placement=self.other_placement,
        )

        self.client.force_login(self.student)

        response = self.post_json(
            "api_daily_log_list",
            {
                "attendance_id": attendance.pk,
                "task_description": "Attempted unauthorized submission.",
            },
        )

        self.assertEqual(response.status_code, 404)

        self.assertFalse(
            DailyLog.objects.filter(
                attendance=attendance
            ).exists()
        )

    # ========================================================
    # INDUSTRY MENTOR REVIEW ENDPOINTS
    # ========================================================

    def test_assigned_mentor_can_approve_attendance(self):
        attendance = self.create_attendance()

        self.client.force_login(self.mentor)

        response = self.post_json(
            "api_attendance_review",
            {
                "decision": "approved",
            },
            record_id=attendance.pk,
        )

        attendance.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(attendance.status, "approved")
        self.assertEqual(attendance.reviewed_by, self.mentor)
        self.assertIsNotNone(attendance.reviewed_at)

    def test_attendance_rejection_requires_remarks(self):
        attendance = self.create_attendance()

        self.client.force_login(self.mentor)

        response = self.post_json(
            "api_attendance_review",
            {
                "decision": "rejected",
                "remarks": "   ",
            },
            record_id=attendance.pk,
        )

        attendance.refresh_from_db()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(attendance.status, "pending")

    def test_unassigned_mentor_cannot_review_attendance(self):
        attendance = self.create_attendance()

        self.client.force_login(self.other_mentor)

        response = self.post_json(
            "api_attendance_review",
            {
                "decision": "approved",
            },
            record_id=attendance.pk,
        )

        self.assertEqual(response.status_code, 404)

    def test_faculty_adviser_cannot_approve_workplace_attendance(self):
        attendance = self.create_attendance()

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_attendance_review",
            {
                "decision": "approved",
            },
            record_id=attendance.pk,
        )

        attendance.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(attendance.status, "pending")

    def test_assigned_mentor_can_approve_daily_log(self):
        attendance = self.create_attendance()

        daily_log = self.create_daily_log(
            attendance,
        )

        self.client.force_login(self.mentor)

        response = self.post_json(
            "api_daily_log_review",
            {
                "decision": "approved",
            },
            record_id=daily_log.pk,
        )

        daily_log.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(daily_log.status, "approved")
        self.assertEqual(daily_log.reviewed_by, self.mentor)
        self.assertIsNotNone(daily_log.reviewed_at)

    # ========================================================
    # PLACEMENT PROGRESS ENDPOINT
    # ========================================================

    def test_student_progress_includes_approved_pending_and_rejected_hours(self):
        today = timezone.localdate()

        approved_attendance = self.create_attendance(
            work_date=today - timedelta(days=3),
            hours=8,
            status="approved",
        )

        self.create_daily_log(
            approved_attendance,
            status="approved",
        )

        pending_attendance = self.create_attendance(
            work_date=today - timedelta(days=2),
            hours=4,
            status="pending",
        )

        self.create_daily_log(
            pending_attendance,
            status="pending",
        )

        self.create_attendance(
            work_date=today - timedelta(days=1),
            hours=2,
            status="rejected",
        )

        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_placement_progress")
        )

        self.assertEqual(response.status_code, 200)

        progress = response.json()["results"][0]["progress"]

        self.assertEqual(progress["approved_hours"], "8.00")
        self.assertEqual(progress["pending_hours"], "4.00")
        self.assertEqual(progress["rejected_hours"], "2.00")
        self.assertEqual(progress["remaining_hours"], "112.00")
        self.assertEqual(progress["completion_percentage"], "6.67")

    def test_student_progress_only_includes_own_placements(self):
        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_placement_progress")
        )

        self.assertEqual(response.status_code, 200)

        body = response.json()

        self.assertEqual(body["count"], 1)

        self.assertEqual(
            body["results"][0]["placement"]["id"],
            self.placement.pk,
        )

    def test_assigned_faculty_adviser_can_view_placement_progress(self):
        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse("api_placement_progress")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)

    def test_industry_mentor_only_sees_assigned_placement_progress(self):
        self.client.force_login(self.mentor)

        response = self.client.get(
            reverse("api_placement_progress")
        )

        self.assertEqual(response.status_code, 200)

        body = response.json()

        self.assertEqual(body["count"], 1)

        self.assertEqual(
            body["results"][0]["placement"]["id"],
            self.placement.pk,
        )

    def test_system_admin_cannot_access_student_progress_endpoint(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("api_placement_progress")
        )

        self.assertEqual(response.status_code, 403)

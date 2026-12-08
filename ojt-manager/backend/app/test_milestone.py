
"""
OJT MANAGER — PHASE 6.1 MILESTONE MANAGEMENT TESTS

Coverage:
1. Faculty Adviser milestone creation.
2. Placement ownership validation.
3. Stakeholder permission separation.
4. Student and Adviser read access.
5. Milestone update validation.
6. Protection after student submission.
7. Cancellation and record preservation.
"""

import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    InternshipPlacement,
    Milestone,
    MilestoneSubmission,
    Organization,
    UserProfile,
)


User = get_user_model()


class MilestoneManagementAPITests(TestCase):

    password = "OJT_Milestone_TestPassword_2026!"

    def setUp(self):

        self.student = self.create_user(
            "milestone_student", "student"
        )

        self.other_student = self.create_user(
            "milestone_other_student", "student"
        )

        self.adviser = self.create_user(
            "milestone_adviser", "faculty_adviser"
        )

        self.other_adviser = self.create_user(
            "milestone_other_adviser", "faculty_adviser"
        )

        self.mentor = self.create_user(
            "milestone_mentor", "industry_mentor"
        )

        self.admin = self.create_user(
            "milestone_admin", "system_admin"
        )

        self.organization = Organization.objects.create(
            name="Milestone Test Organization"
        )

        self.other_organization = Organization.objects.create(
            name="Other Milestone Test Organization"
        )

        self.placement = self.create_placement(
            student=self.student,
            adviser=self.adviser,
            organization=self.organization,
        )

        self.other_placement = self.create_placement(
            student=self.other_student,
            adviser=self.other_adviser,
            organization=self.other_organization,
        )

    # ========================================================
    # TEST FIXTURES
    # ========================================================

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

    def create_placement(
        self,
        *,
        student,
        adviser,
        organization,
    ):

        today = timezone.localdate()

        return InternshipPlacement.objects.create(
            student=student,
            organization=organization,
            industry_mentor=self.mentor,
            faculty_adviser=adviser,
            required_hours="120.00",
            start_date=today - timedelta(days=15),
            end_date=today + timedelta(days=90),
            status="active",
        )

    def create_milestone(
        self,
        *,
        placement=None,
        created_by=None,
        title="Complete OJT Orientation",
        status="open",
    ):

        return Milestone.objects.create(
            placement=placement or self.placement,
            created_by=created_by or self.adviser,
            title=title,
            description="Submit the required orientation output.",
            due_date=timezone.localdate() + timedelta(days=7),
            status=status,
        )

    def post_json(self, route_name, data, **kwargs):

        return self.client.post(
            reverse(route_name, kwargs=kwargs),
            data=json.dumps(data),
            content_type="application/json",
        )

    def patch_json(self, route_name, data, **kwargs):

        return self.client.patch(
            reverse(route_name, kwargs=kwargs),
            data=json.dumps(data),
            content_type="application/json",
        )

    # ========================================================
    # 1. MILESTONE CREATION TESTS
    # ========================================================

    def test_assigned_adviser_can_create_milestone(self):

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Complete Technical Documentation",
                "description": "Prepare the required OJT documentation.",
                "due_date": (
                    timezone.localdate() + timedelta(days=14)
                ).isoformat(),
            },
        )

        self.assertEqual(response.status_code, 201)

        body = response.json()

        self.assertTrue(body["success"])

        milestone = Milestone.objects.get(
            pk=body["result"]["id"]
        )

        self.assertEqual(
            milestone.placement,
            self.placement,
        )

        self.assertEqual(
            milestone.created_by,
            self.adviser,
        )

        self.assertEqual(
            milestone.status,
            "open",
        )

        self.assertEqual(
            milestone.title,
            "Complete Technical Documentation",
        )

    def test_adviser_cannot_create_milestone_for_unassigned_placement(self):

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.other_placement.pk,
                "title": "Unauthorized Milestone",
            },
        )

        self.assertEqual(response.status_code, 404)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_student_cannot_create_milestone(self):

        self.client.force_login(self.student)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Student-Created Milestone",
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_industry_mentor_cannot_create_milestone(self):

        self.client.force_login(self.mentor)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Mentor-Created Milestone",
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_system_admin_cannot_create_academic_milestone(self):

        self.client.force_login(self.admin)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Admin-Created Milestone",
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_create_rejects_missing_title(self):

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_create_rejects_invalid_due_date(self):

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Valid title",
                "due_date": "not-a-date",
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    def test_create_rejects_unsupported_fields(self):

        self.client.force_login(self.adviser)

        response = self.post_json(
            "api_milestone_list",
            {
                "placement_id": self.placement.pk,
                "title": "Valid title",
                "status": "completed",
                "created_by": self.student.pk,
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Milestone.objects.count(),
            0,
        )

    # ========================================================
    # 2. MILESTONE LIST AND DETAIL ACCESS TESTS
    # ========================================================

    def test_student_only_sees_milestones_for_own_placement(self):

        own = self.create_milestone()

        other = self.create_milestone(
            placement=self.other_placement,
            created_by=self.other_adviser,
            title="Other Student Milestone",
        )

        self.client.force_login(self.student)

        response = self.client.get(
            reverse("api_milestone_list")
        )

        self.assertEqual(response.status_code, 200)

        ids = {
            item["id"]
            for item in response.json()["results"]
        }

        self.assertEqual(ids, {own.pk})
        self.assertNotIn(other.pk, ids)

    def test_adviser_only_sees_milestones_for_advised_placements(self):

        own = self.create_milestone()

        other = self.create_milestone(
            placement=self.other_placement,
            created_by=self.other_adviser,
            title="Other Adviser Milestone",
        )

        self.client.force_login(self.adviser)

        response = self.client.get(
            reverse("api_milestone_list")
        )

        self.assertEqual(response.status_code, 200)

        ids = {
            item["id"]
            for item in response.json()["results"]
        }

        self.assertEqual(ids, {own.pk})
        self.assertNotIn(other.pk, ids)

    def test_student_can_view_own_milestone_detail(self):

        milestone = self.create_milestone()

        self.client.force_login(self.student)

        response = self.client.get(
            reverse(
                "api_milestone_detail",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["result"]["id"],
            milestone.pk,
        )

    def test_student_cannot_view_another_students_milestone(self):

        milestone = self.create_milestone(
            placement=self.other_placement,
            created_by=self.other_adviser,
        )

        self.client.force_login(self.student)

        response = self.client.get(
            reverse(
                "api_milestone_detail",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_unassigned_adviser_cannot_view_milestone_detail(self):

        milestone = self.create_milestone()

        self.client.force_login(self.other_adviser)

        response = self.client.get(
            reverse(
                "api_milestone_detail",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_industry_mentor_cannot_list_milestones(self):

        self.client.force_login(self.mentor)

        response = self.client.get(
            reverse("api_milestone_list")
        )

        self.assertEqual(response.status_code, 403)

    def test_system_admin_cannot_list_academic_milestones(self):

        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("api_milestone_list")
        )

        self.assertEqual(response.status_code, 403)

    # ========================================================
    # 3. MILESTONE UPDATE TESTS
    # ========================================================

    def test_assigned_adviser_can_update_open_milestone(self):

        milestone = self.create_milestone()

        self.client.force_login(self.adviser)

        response = self.patch_json(
            "api_milestone_detail",
            {
                "title": "Updated OJT Orientation",
                "description": "Updated academic instructions.",
                "due_date": (
                    timezone.localdate() + timedelta(days=21)
                ).isoformat(),
            },
            record_id=milestone.pk,
        )

        self.assertEqual(response.status_code, 200)

        milestone.refresh_from_db()

        self.assertEqual(
            milestone.title,
            "Updated OJT Orientation",
        )

        self.assertEqual(
            milestone.description,
            "Updated academic instructions.",
        )

    def test_adviser_cannot_update_milestone_from_other_placement(self):

        milestone = self.create_milestone(
            placement=self.other_placement,
            created_by=self.other_adviser,
        )

        self.client.force_login(self.adviser)

        response = self.patch_json(
            "api_milestone_detail",
            {
                "title": "Unauthorized change",
            },
            record_id=milestone.pk,
        )

        self.assertEqual(response.status_code, 404)

        milestone.refresh_from_db()

        self.assertNotEqual(
            milestone.title,
            "Unauthorized change",
        )

    def test_adviser_cannot_update_milestone_after_student_submission(self):

        milestone = self.create_milestone()

        MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=self.student,
            submission_notes="Initial submission.",
        )

        self.client.force_login(self.adviser)

        response = self.patch_json(
            "api_milestone_detail",
            {
                "title": "Changed after submission",
            },
            record_id=milestone.pk,
        )

        self.assertEqual(response.status_code, 409)

        milestone.refresh_from_db()

        self.assertNotEqual(
            milestone.title,
            "Changed after submission",
        )

    def test_student_cannot_update_milestone(self):

        milestone = self.create_milestone()

        self.client.force_login(self.student)

        response = self.patch_json(
            "api_milestone_detail",
            {
                "title": "Student changed title",
            },
            record_id=milestone.pk,
        )

        self.assertEqual(response.status_code, 403)

    def test_update_rejects_empty_payload(self):

        milestone = self.create_milestone()

        self.client.force_login(self.adviser)

        response = self.patch_json(
            "api_milestone_detail",
            {},
            record_id=milestone.pk,
        )

        self.assertEqual(response.status_code, 400)

    # ========================================================
    # 4. MILESTONE CANCELLATION TESTS
    # ========================================================

    def test_assigned_adviser_can_cancel_open_milestone(self):

        milestone = self.create_milestone()

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_milestone_cancel",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        milestone.refresh_from_db()

        self.assertEqual(
            milestone.status,
            "cancelled",
        )

    def test_cancel_preserves_milestone_record(self):

        milestone = self.create_milestone()

        milestone_id = milestone.pk

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_milestone_cancel",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            Milestone.objects.filter(
                pk=milestone_id
            ).exists()
        )

    def test_adviser_cannot_cancel_milestone_with_submission(self):

        milestone = self.create_milestone()

        MilestoneSubmission.objects.create(
            milestone=milestone,
            submitted_by=self.student,
            submission_notes="Student has started the requirement.",
        )

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_milestone_cancel",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 409)

        milestone.refresh_from_db()

        self.assertEqual(
            milestone.status,
            "open",
        )

    def test_adviser_cannot_cancel_milestone_twice(self):

        milestone = self.create_milestone(
            status="cancelled"
        )

        self.client.force_login(self.adviser)

        response = self.client.post(
            reverse(
                "api_milestone_cancel",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 409)

    def test_student_cannot_cancel_milestone(self):

        milestone = self.create_milestone()

        self.client.force_login(self.student)

        response = self.client.post(
            reverse(
                "api_milestone_cancel",
                kwargs={"record_id": milestone.pk},
            )
        )

        self.assertEqual(response.status_code, 403)

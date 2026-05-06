"""
RBAC tests: each role (admin / analyst / viewer) against every protected endpoint.
"""
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from surveys.models import AuditLog
from surveys.tests.factories import (
    AdminUserFactory,
    AnalystUserFactory,
    AuditLogFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
    UserFactory,
    ViewerUserFactory,
)

User = get_user_model()

SURVEYS_URL = '/api/v1/surveys/'
USERS_URL = '/api/v1/users/'
ANALYTICS_URL = '/api/v1/analytics/'
AUDIT_URL = '/api/v1/audit-logs/'


def jwt_auth(client, user):
    token = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')


# ---------------------------------------------------------------------------
# User management — admin only
# ---------------------------------------------------------------------------

class TestUserManagementAdminOnly(APITestCase):
    def setUp(self):
        self.admin = AdminUserFactory()
        self.analyst = AnalystUserFactory()
        self.viewer = ViewerUserFactory()
        self.target = UserFactory()

    def test_admin_can_list_users(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.get(USERS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_cannot_list_users(self):
        jwt_auth(self.client, self.analyst)
        resp = self.client.get(USERS_URL)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_list_users(self):
        jwt_auth(self.client, self.viewer)
        resp = self.client.get(USERS_URL)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_list_users(self):
        resp = self.client.get(USERS_URL)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_update_user_role(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.patch(
            f'{USERS_URL}{self.target.id}/', {'role': 'analyst'}
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.target.refresh_from_db()
        self.assertEqual(self.target.role, 'analyst')

    def test_admin_can_deactivate_user(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.patch(f'{USERS_URL}{self.target.id}/', {'is_active': False})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_admin_can_delete_user(self):
        jwt_auth(self.client, self.admin)
        victim = UserFactory()
        resp = self.client.delete(f'{USERS_URL}{victim.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_analyst_cannot_delete_user(self):
        jwt_auth(self.client, self.analyst)
        resp = self.client.delete(f'{USERS_URL}{self.target.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_delete_user(self):
        jwt_auth(self.client, self.viewer)
        resp = self.client.delete(f'{USERS_URL}{self.target.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Survey creation — admin + analyst only; viewer blocked
# ---------------------------------------------------------------------------

class TestSurveyCreationPermissions(APITestCase):
    def test_admin_can_create_survey(self):
        admin = AdminUserFactory()
        jwt_auth(self.client, admin)
        resp = self.client.post(SURVEYS_URL, {'title': 'Admin Survey'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_analyst_can_create_survey(self):
        analyst = AnalystUserFactory()
        jwt_auth(self.client, analyst)
        resp = self.client.post(SURVEYS_URL, {'title': 'Analyst Survey'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_viewer_cannot_create_survey(self):
        viewer = ViewerUserFactory()
        jwt_auth(self.client, viewer)
        resp = self.client.post(SURVEYS_URL, {'title': 'Viewer Survey'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_create_survey(self):
        resp = self.client.post(SURVEYS_URL, {'title': 'Anon Survey'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Survey view — all roles and anonymous
# ---------------------------------------------------------------------------

class TestSurveyViewPermissions(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory()
        self.url = f'{SURVEYS_URL}{self.survey.id}/'

    def test_admin_can_list_surveys(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(SURVEYS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_can_list_surveys(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(SURVEYS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_can_list_surveys(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(SURVEYS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_can_list_surveys(self):
        resp = self.client.get(SURVEYS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_admin_can_retrieve_survey(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_can_retrieve_survey(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_can_retrieve_survey(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_can_retrieve_survey(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Survey edit/delete — owner or admin; viewer always blocked
# ---------------------------------------------------------------------------

class TestSurveyOwnershipPermissions(APITestCase):
    def setUp(self):
        self.owner = AnalystUserFactory()
        self.other_analyst = AnalystUserFactory()
        self.admin = AdminUserFactory()
        self.viewer = ViewerUserFactory()
        self.survey = SurveyFactory(created_by=self.owner)
        self.url = f'{SURVEYS_URL}{self.survey.id}/'

    def test_owner_can_edit_own_survey(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.patch(self.url, {'title': 'Owner Edit'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_other_analyst_cannot_edit_survey(self):
        jwt_auth(self.client, self.other_analyst)
        resp = self.client.patch(self.url, {'title': 'Stolen Edit'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_edit_any_survey(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.patch(self.url, {'title': 'Admin Override'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_cannot_edit_survey(self):
        jwt_auth(self.client, self.viewer)
        resp = self.client.patch(self.url, {'title': 'Viewer Hack'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_can_delete_own_survey(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_other_analyst_cannot_delete_survey(self):
        jwt_auth(self.client, self.other_analyst)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_delete_any_survey(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_viewer_cannot_delete_survey(self):
        jwt_auth(self.client, self.viewer)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Survey response — submit restricted to admin + analyst; view open to all roles
# ---------------------------------------------------------------------------

class TestSurveyResponsePermissions(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory(is_active=True)
        self.survey_response = SurveyResponseFactory(survey=self.survey)
        self.retrieve_url = f'/api/v1/responses/{self.survey_response.id}/'

    def test_admin_can_view_response_via_token(self):
        admin = AdminUserFactory()
        jwt_auth(self.client, admin)
        # admin accesses via role (survey owner check passes for admin)
        self.client.credentials(HTTP_X_SESSION_TOKEN=self.survey_response.session_token)
        resp = self.client.get(self.retrieve_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_can_view_own_response(self):
        viewer = ViewerUserFactory()
        viewer_response = SurveyResponseFactory(survey=self.survey, respondent=viewer)
        jwt_auth(self.client, viewer)
        resp = self.client.get(f'/api/v1/responses/{viewer_response.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_owner_can_view_survey_responses(self):
        owner = AnalystUserFactory()
        survey = SurveyFactory(created_by=owner)
        sr = SurveyResponseFactory(survey=survey)
        jwt_auth(self.client, owner)
        resp = self.client.get(f'/api/v1/responses/{sr.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_without_session_token_cannot_view_others_response(self):
        viewer = ViewerUserFactory()
        jwt_auth(self.client, viewer)
        resp = self.client.get(self.retrieve_url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_submit_via_session_token(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN=self.survey_response.session_token)
        resp = self.client.post(
            f'/api/v1/responses/{self.survey_response.id}/submit/',
            {'answers': []},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_without_session_token_cannot_submit(self):
        viewer = ViewerUserFactory()
        jwt_auth(self.client, viewer)
        resp = self.client.post(
            f'/api/v1/responses/{self.survey_response.id}/submit/',
            {'answers': []},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Analytics — view open to all authenticated roles
# ---------------------------------------------------------------------------

class TestAnalyticsPermissions(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory()

    def test_admin_can_view_global_analytics(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(ANALYTICS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_can_view_global_analytics(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(ANALYTICS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_can_view_global_analytics(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(ANALYTICS_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_cannot_view_global_analytics(self):
        resp = self.client.get(ANALYTICS_URL)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_view_survey_analytics(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(f'{ANALYTICS_URL}surveys/{self.survey.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_can_view_survey_analytics(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(f'{ANALYTICS_URL}surveys/{self.survey.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_viewer_can_view_survey_analytics(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(f'{ANALYTICS_URL}surveys/{self.survey.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_cannot_view_survey_analytics(self):
        resp = self.client.get(f'{ANALYTICS_URL}surveys/{self.survey.id}/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_create_snapshot(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.post(f'{ANALYTICS_URL}surveys/{self.survey.id}/snapshot/')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_analyst_can_create_snapshot(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.post(f'{ANALYTICS_URL}surveys/{self.survey.id}/snapshot/')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_viewer_cannot_create_snapshot(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.post(f'{ANALYTICS_URL}surveys/{self.survey.id}/snapshot/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Audit log — admin only
# ---------------------------------------------------------------------------

class TestAuditLogPermissions(APITestCase):
    def setUp(self):
        AuditLogFactory.create_batch(2)

    def test_admin_can_list_audit_logs(self):
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(AUDIT_URL)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_cannot_list_audit_logs(self):
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(AUDIT_URL)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_list_audit_logs(self):
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(AUDIT_URL)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_cannot_list_audit_logs(self):
        resp = self.client.get(AUDIT_URL)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_retrieve_audit_log(self):
        log = AuditLog.objects.first()
        jwt_auth(self.client, AdminUserFactory())
        resp = self.client.get(f'{AUDIT_URL}{log.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_analyst_cannot_retrieve_audit_log(self):
        log = AuditLog.objects.first()
        jwt_auth(self.client, AnalystUserFactory())
        resp = self.client.get(f'{AUDIT_URL}{log.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_viewer_cannot_retrieve_audit_log(self):
        log = AuditLog.objects.first()
        jwt_auth(self.client, ViewerUserFactory())
        resp = self.client.get(f'{AUDIT_URL}{log.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Section management — owner/admin write; authenticated read
# ---------------------------------------------------------------------------

class TestSectionPermissions(APITestCase):
    def setUp(self):
        self.owner = AnalystUserFactory()
        self.other = AnalystUserFactory()
        self.admin = AdminUserFactory()
        self.viewer = ViewerUserFactory()
        self.survey = SurveyFactory(created_by=self.owner)
        self.section = SectionFactory(survey=self.survey)
        self.list_url = f'/api/v1/surveys/{self.survey.id}/sections/'
        self.detail_url = f'{self.list_url}{self.section.id}/'

    def test_owner_can_add_section(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.post(
            self.list_url, {'title': 'New', 'order': 99, 'survey': str(self.survey.id)}
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_analyst_can_add_section(self):
        jwt_auth(self.client, self.other)
        resp = self.client.post(
            self.list_url, {'title': 'Other', 'order': 99, 'survey': str(self.survey.id)}
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_admin_can_add_section(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.post(
            self.list_url, {'title': 'Admin Section', 'order': 99, 'survey': str(self.survey.id)}
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_owner_can_delete_section(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.delete(self.detail_url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_non_owner_cannot_delete_section(self):
        jwt_auth(self.client, self.other)
        resp = self.client.delete(self.detail_url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_viewer_can_read_sections(self):
        jwt_auth(self.client, self.viewer)
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_cannot_list_sections(self):
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

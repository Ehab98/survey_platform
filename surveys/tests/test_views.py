from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from surveys.models import Answer, Field, SurveyResponse

from .factories import (
    AdminUserFactory,
    AnswerFactory,
    CreatorUserFactory,
    FieldFactory,
    FieldOptionFactory,
    RespondentUserFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
    UserFactory,
)


def jwt_auth(client, user):
    token = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')


class TestSurveyList(APITestCase):
    url = '/api/v1/surveys/'

    def test_anonymous_can_list_surveys(self):
        SurveyFactory.create_batch(3)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(resp.data['count'], 3)

    def test_anonymous_can_retrieve_survey(self):
        survey = SurveyFactory()
        resp = self.client.get(f'{self.url}{survey.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['title'], survey.title)

    def test_authenticated_user_can_create_survey(self):
        creator = CreatorUserFactory()
        jwt_auth(self.client, creator)
        resp = self.client.post(self.url, {'title': 'New Survey', 'description': 'desc'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['title'], 'New Survey')

    def test_anonymous_cannot_create_survey(self):
        resp = self.client.post(self.url, {'title': 'Anon Survey'})
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_created_by_auto_set_to_requesting_user(self):
        creator = CreatorUserFactory()
        jwt_auth(self.client, creator)
        resp = self.client.post(self.url, {'title': 'Mine'})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['created_by'], str(creator.id))


class TestSurveyPermissions(APITestCase):
    def setUp(self):
        self.owner = CreatorUserFactory()
        self.other = CreatorUserFactory()
        self.admin = AdminUserFactory()
        self.respondent = RespondentUserFactory()
        self.survey = SurveyFactory(created_by=self.owner)
        self.url = f'/api/v1/surveys/{self.survey.id}/'

    def test_owner_can_update_survey(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.patch(self.url, {'title': 'Updated'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_non_owner_cannot_update_survey(self):
        jwt_auth(self.client, self.other)
        resp = self.client.patch(self.url, {'title': 'Hijacked'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_update_any_survey(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.patch(self.url, {'title': 'Admin Edit'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_owner_can_delete_survey(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_non_owner_cannot_delete_survey(self):
        jwt_auth(self.client, self.other)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_delete_any_survey(self):
        jwt_auth(self.client, self.admin)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_respondent_cannot_update_survey(self):
        jwt_auth(self.client, self.respondent)
        resp = self.client.patch(self.url, {'title': 'Respondent Edit'})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


class TestSurveySearch(APITestCase):
    def test_search_by_title(self):
        SurveyFactory(title='Customer Feedback')
        SurveyFactory(title='Employee Pulse')
        resp = self.client.get('/api/v1/surveys/?search=Customer')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        titles = [s['title'] for s in resp.data['results']]
        self.assertIn('Customer Feedback', titles)
        self.assertNotIn('Employee Pulse', titles)


class TestSurveyStart(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory(is_active=True)
        self.url = f'/api/v1/surveys/{self.survey.id}/start/'

    def test_anonymous_can_start_survey(self):
        resp = self.client.post(self.url)
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn('session_token', resp.data)
        self.assertIn('id', resp.data)

    def test_authenticated_user_can_start_survey(self):
        user = RespondentUserFactory()
        jwt_auth(self.client, user)
        resp = self.client.post(self.url)
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_inactive_survey_returns_404(self):
        inactive = SurveyFactory(is_active=False)
        resp = self.client.post(f'/api/v1/surveys/{inactive.id}/start/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_start_creates_in_progress_response(self):
        resp = self.client.post(self.url)
        response_id = resp.data['id']
        db_obj = SurveyResponse.objects.get(id=response_id)
        self.assertEqual(db_obj.status, SurveyResponse.Status.IN_PROGRESS)

class TestSectionViewSet(APITestCase):
    def setUp(self):
        self.owner = CreatorUserFactory()
        self.other = CreatorUserFactory()
        self.survey = SurveyFactory(created_by=self.owner)
        self.list_url = f'/api/v1/surveys/{self.survey.id}/sections/'

    def test_authenticated_user_can_list_sections(self):
        SectionFactory(survey=self.survey)
        jwt_auth(self.client, self.owner)
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_anonymous_cannot_list_sections(self):
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_can_create_section(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.post(
            self.list_url,
            {'title': 'New Section', 'order': 0, 'survey': str(self.survey.id)},
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_any_authenticated_user_can_create_section(self):
        jwt_auth(self.client, self.other)
        resp = self.client.post(
            self.list_url,
            {'title': 'Other Section', 'order': 1, 'survey': str(self.survey.id)},
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_owner_can_delete_section(self):
        section = SectionFactory(survey=self.survey)
        jwt_auth(self.client, self.owner)
        resp = self.client.delete(f'{self.list_url}{section.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)


class TestFieldViewSet(APITestCase):
    def setUp(self):
        self.owner = CreatorUserFactory()
        self.survey = SurveyFactory(created_by=self.owner)
        self.section = SectionFactory(survey=self.survey)
        self.list_url = f'/api/v1/sections/{self.section.id}/fields/'

    def test_owner_can_create_field(self):
        jwt_auth(self.client, self.owner)
        resp = self.client.post(self.list_url, {
            'label': 'Your Name',
            'field_type': 'text',
            'is_required': True,
            'order': 0,
            'section': str(self.section.id),
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_any_authenticated_user_can_create_field(self):
        other = CreatorUserFactory()
        jwt_auth(self.client, other)
        resp = self.client.post(self.list_url, {
            'label': 'Other Field',
            'field_type': 'text',
            'order': 1,
            'section': str(self.section.id),
        })
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

    def test_list_fields_requires_auth(self):
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authenticated_owner_can_list_fields(self):
        FieldFactory(section=self.section)
        jwt_auth(self.client, self.owner)
        resp = self.client.get(self.list_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

class TestResponseRetrieve(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory()
        self.response = SurveyResponseFactory(survey=self.survey)
        self.url = f'/api/v1/responses/{self.response.id}/'

    def test_access_via_session_token_header(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN=self.response.session_token)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_access_via_session_token_query_param(self):
        resp = self.client.get(f'{self.url}?session_token={self.response.session_token}')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_wrong_token_denied(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN='wrong-token')
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_respondent_can_access_own_response(self):
        user = RespondentUserFactory()
        response = SurveyResponseFactory(survey=self.survey, respondent=user)
        jwt_auth(self.client, user)
        resp = self.client.get(f'/api/v1/responses/{response.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_survey_owner_can_access_response(self):
        owner = CreatorUserFactory()
        survey = SurveyFactory(created_by=owner)
        response = SurveyResponseFactory(survey=survey)
        jwt_auth(self.client, owner)
        resp = self.client.get(f'/api/v1/responses/{response.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_admin_can_access_any_response(self):
        admin = AdminUserFactory()
        jwt_auth(self.client, admin)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)


class TestResponseSubmit(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory()
        self.section = SectionFactory(survey=self.survey)
        self.field = FieldFactory(section=self.section, field_type=Field.FieldType.TEXT)
        self.response = SurveyResponseFactory(survey=self.survey)
        self.url = f'/api/v1/responses/{self.response.id}/submit/'

    def _post(self, answers=None, token=None):
        tok = token or self.response.session_token
        self.client.credentials(HTTP_X_SESSION_TOKEN=tok)
        payload = {'answers': answers or []}
        return self.client.post(self.url, payload, format='json')

    def test_submit_saves_answer(self):
        resp = self._post(answers=[{'field': str(self.field.id), 'value': 'Test answer'}])
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.response.answers.count(), 1)

    def test_submit_returns_visibility_map(self):
        resp = self._post()
        self.assertIn('visibility', resp.data)

    def test_submit_returns_resolved_options(self):
        resp = self._post()
        self.assertIn('resolved_options', resp.data)

    def test_submit_to_completed_response_fails(self):
        self.response.status = SurveyResponse.Status.COMPLETED
        self.response.save()
        resp = self._post()
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_wrong_token_cannot_submit(self):
        resp = self._post(token='bad-token')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_submit_allows_partial_answers_for_required_fields(self):
        # Submit is a partial-save endpoint; required-field enforcement happens at complete.
        FieldFactory(section=self.section, is_required=True)
        resp = self._post(answers=[])
        self.assertEqual(resp.status_code, status.HTTP_200_OK)


class TestResponseComplete(APITestCase):
    def setUp(self):
        self.survey = SurveyFactory()
        self.section = SectionFactory(survey=self.survey)
        self.field = FieldFactory(section=self.section, is_required=True)
        self.response = SurveyResponseFactory(survey=self.survey)
        Answer.objects.create(
            response=self.response, field=self.field, value_text='done'
        )
        self.url = f'/api/v1/responses/{self.response.id}/complete/'

    def test_complete_marks_response_completed(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN=self.response.session_token)
        resp = self.client.patch(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.response.refresh_from_db()
        self.assertEqual(self.response.status, SurveyResponse.Status.COMPLETED)

    def test_complete_sets_completed_at(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN=self.response.session_token)
        self.client.patch(self.url)
        self.response.refresh_from_db()
        self.assertIsNotNone(self.response.completed_at)

    def test_wrong_token_cannot_complete(self):
        self.client.credentials(HTTP_X_SESSION_TOKEN='wrong')
        resp = self.client.patch(self.url)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


class TestPartialResponseResume(APITestCase):

    def test_resume_adds_more_answers(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        f1 = FieldFactory(section=section)
        f2 = FieldFactory(section=section)
        response = SurveyResponseFactory(survey=survey)

        self.client.credentials(HTTP_X_SESSION_TOKEN=response.session_token)
        self.client.post(
            f'/api/v1/responses/{response.id}/submit/',
            {'answers': [{'field': str(f1.id), 'value': 'first'}]},
            format='json',
        )
        self.assertEqual(response.answers.count(), 1)

        self.client.post(
            f'/api/v1/responses/{response.id}/submit/',
            {'answers': [{'field': str(f2.id), 'value': 'second'}]},
            format='json',
        )
        self.assertEqual(response.answers.count(), 2)

    def test_resume_overwrites_existing_answer(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section)
        response = SurveyResponseFactory(survey=survey)
        Answer.objects.create(response=response, field=field, value_text='old')

        self.client.credentials(HTTP_X_SESSION_TOKEN=response.session_token)
        self.client.post(
            f'/api/v1/responses/{response.id}/submit/',
            {'answers': [{'field': str(field.id), 'value': 'new'}]},
            format='json',
        )
        answer = response.answers.get(field=field)
        self.assertEqual(answer.value_text, 'new')

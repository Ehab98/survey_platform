import random
import string
import uuid

import requests
from locust import HttpUser, between, events, task

SURVEY_ID: str | None = None

ADMIN_EMAIL = 'ehab@mail.com'
ADMIN_PASSWORD = '123456789e#'
CREATOR_PASSWORD = 'CreatorPass99!'

_admin_token: str | None = None


@events.test_start.add_listener
def _acquire_admin_token(environment):
    global _admin_token
    host = environment.host.rstrip('/')
    r = requests.post(
        f'{host}/api/v1/auth/login/',
        json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD},
        timeout=10,
    )
    if r.status_code == 200:
        _admin_token = r.json().get('access')


def _random_string(length: int = 8) -> str:
    return ''.join(random.choices(string.ascii_lowercase, k=length))


def _value_for_type(field_type: str):
    if field_type in ('number', 'rating', 'scale'):
        return random.randint(1, 10)
    if field_type in ('date',):
        return '2024-06-15'
    if field_type in ('datetime',):
        return '2024-06-15T10:00:00'
    if field_type == 'checkbox':
        return [_random_string(4)]
    return _random_string(12)


def _json_headers(token: str | None = None) -> dict:
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    return headers


class SurveyRespondent(HttpUser):
    weight = 4
    wait_time = between(1, 3)

    survey_id: str | None = None
    field_ids: list[tuple[str, str]] = []

    def on_start(self):
        global SURVEY_ID
        if SURVEY_ID:
            self.survey_id = SURVEY_ID
            self._load_fields()
            return
        resp = self.client.get('/api/v1/surveys/?page_size=1', name='/api/v1/surveys/ [discovery]')
        if resp.status_code == 200:
            results = resp.json().get('results', [])
            if results:
                self.survey_id = results[0]['id']
                SURVEY_ID = self.survey_id
                self._load_fields()

    def _load_fields(self):
        if not self.survey_id:
            return
        resp = self.client.get(
            f'/api/v1/surveys/{self.survey_id}/',
            name='/api/v1/surveys/:id/ [field discovery]',
        )
        if resp.status_code == 200:
            survey = resp.json()
            self.field_ids = [
                (field['id'], field['field_type'])
                for section in survey.get('sections', [])
                for field in section.get('fields', [])
            ]

    @task(5)
    def complete_survey_flow(self):
        if not self.survey_id:
            return

        start_resp = self.client.post(
            f'/api/v1/surveys/{self.survey_id}/start/',
            name='/api/v1/surveys/:id/start/',
        )
        if start_resp.status_code != 201:
            return

        payload = start_resp.json()
        response_id = payload['id']
        session_token = payload['session_token']
        headers = {'X-Session-Token': session_token}

        half = max(1, len(self.field_ids) // 2)
        first_batch = [
            {'field': fid, 'value': _value_for_type(ftype)}
            for fid, ftype in self.field_ids[:half]
        ]
        self.client.post(
            f'/api/v1/responses/{response_id}/submit/',
            json={'answers': first_batch},
            headers=headers,
            name='/api/v1/responses/:id/submit/',
        )

        second_batch = [
            {'field': fid, 'value': _value_for_type(ftype)}
            for fid, ftype in self.field_ids[half:]
        ]
        self.client.post(
            f'/api/v1/responses/{response_id}/submit/',
            json={'answers': second_batch},
            headers=headers,
            name='/api/v1/responses/:id/submit/ [resume]',
        )

        self.client.patch(
            f'/api/v1/responses/{response_id}/complete/',
            headers=headers,
            name='/api/v1/responses/:id/complete/',
        )

    @task(2)
    def browse_surveys(self):
        self.client.get('/api/v1/surveys/', name='/api/v1/surveys/ [browse]')

    @task(1)
    def retrieve_survey_detail(self):
        if self.survey_id:
            self.client.get(
                f'/api/v1/surveys/{self.survey_id}/',
                name='/api/v1/surveys/:id/ [detail]',
            )


class AuthenticatedCreator(HttpUser):
    weight = 1
    wait_time = between(2, 5)

    access_token: str | None = None

    def on_start(self):
        uid = _random_string(10)
        email = f'creator_{uid}@example.com'
        self.client.post(
            '/api/v1/auth/register/',
            json={
                'email': email,
                'username': f'creator_{uid}',
                'password': CREATOR_PASSWORD,
                'password_confirm': CREATOR_PASSWORD,
                'first_name': 'Load',
                'last_name': 'Test',
            },
            name='/api/v1/auth/register/',
        )
        resp = self.client.post(
            '/api/v1/auth/login/',
            json={'email': email, 'password': CREATOR_PASSWORD},
            name='/api/v1/auth/login/',
        )
        if resp.status_code == 200:
            self.access_token = resp.json().get('access')

    @task(3)
    def create_and_delete_survey(self):
        if not self.access_token:
            return
        headers = _json_headers(self.access_token)
        create_resp = self.client.post(
            '/api/v1/surveys/',
            json={'title': f'Load Test Survey {_random_string(6)}', 'description': 'locust'},
            headers=headers,
            name='/api/v1/surveys/ [create]',
        )
        if create_resp.status_code == 201:
            survey_id = create_resp.json()['id']
            self.client.delete(
                f'/api/v1/surveys/{survey_id}/',
                headers=headers,
                name='/api/v1/surveys/:id/ [delete]',
            )

    @task(2)
    def list_own_surveys(self):
        if not self.access_token:
            return
        self.client.get(
            '/api/v1/surveys/',
            headers=_json_headers(self.access_token),
            name='/api/v1/surveys/ [creator list]',
        )

    @task(1)
    def refresh_token(self):
        pass

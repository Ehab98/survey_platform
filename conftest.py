import os

import django
import pytest

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.test_settings')


@pytest.fixture
def admin_user(db):
    from surveys.tests.factories import AdminUserFactory
    return AdminUserFactory()


@pytest.fixture
def analyst_user(db):
    from surveys.tests.factories import AnalystUserFactory
    return AnalystUserFactory()


@pytest.fixture
def viewer_user(db):
    from surveys.tests.factories import ViewerUserFactory
    return ViewerUserFactory()


# Backward-compatible aliases.
@pytest.fixture
def creator_user(db, analyst_user):
    return analyst_user


@pytest.fixture
def respondent_user(db, viewer_user):
    return viewer_user


@pytest.fixture
def survey(db, creator_user):
    from surveys.tests.factories import SurveyFactory
    return SurveyFactory(created_by=creator_user)


@pytest.fixture
def survey_with_fields(db, creator_user):
    """Survey  Section  3 fields (text, number, required text)."""
    from surveys.tests.factories import FieldFactory, SectionFactory, SurveyFactory
    from surveys.models import Field
    s = SurveyFactory(created_by=creator_user)
    sec = SectionFactory(survey=s)
    FieldFactory(section=sec, field_type=Field.FieldType.TEXT, is_required=False)
    FieldFactory(section=sec, field_type=Field.FieldType.NUMBER, is_required=False)
    FieldFactory(section=sec, field_type=Field.FieldType.TEXT, is_required=True, label='Required Field')
    return s



@pytest.fixture
def survey_response(db, survey):
    from surveys.tests.factories import SurveyResponseFactory
    return SurveyResponseFactory(survey=survey)


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def admin_client(db, admin_user):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    token = RefreshToken.for_user(admin_user).access_token
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client


@pytest.fixture
def creator_client(db, creator_user):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    token = RefreshToken.for_user(creator_user).access_token
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client


@pytest.fixture
def respondent_client(db, respondent_user):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    token = RefreshToken.for_user(respondent_user).access_token
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client

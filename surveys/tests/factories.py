"""
factory_boy factories for the full survey platform model graph.

Install: pip install factory-boy
"""
import secrets

import factory
from django.contrib.auth import get_user_model
from factory.django import DjangoModelFactory

from surveys.models import (
    Answer,
    AuditLog,
    ConditionalLogic,
    Field,
    FieldDependency,
    FieldOption,
    Section,
    Survey,
    SurveyResponse,
)

User = get_user_model()

class UserFactory(DjangoModelFactory):
    class Meta:
        model = User
        django_get_or_create = ('email',)
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f'user{n}@example.com')
    username = factory.Sequence(lambda n: f'user{n}')
    first_name = 'Test'
    last_name = 'User'
    password = factory.PostGenerationMethodCall('set_password', 'password123')
    role = User.Role.VIEWER
    is_active = True

    class Params:
        admin = factory.Trait(role=User.Role.ADMIN)
        analyst = factory.Trait(role=User.Role.ANALYST)
        viewer = factory.Trait(role=User.Role.VIEWER)


class AdminUserFactory(UserFactory):
    role = User.Role.ADMIN
    email = factory.Sequence(lambda n: f'admin{n}@example.com')
    username = factory.Sequence(lambda n: f'admin{n}')


class AnalystUserFactory(UserFactory):
    role = User.Role.ANALYST
    email = factory.Sequence(lambda n: f'analyst{n}@example.com')
    username = factory.Sequence(lambda n: f'analyst{n}')


class ViewerUserFactory(UserFactory):
    role = User.Role.VIEWER
    email = factory.Sequence(lambda n: f'viewer{n}@example.com')
    username = factory.Sequence(lambda n: f'viewer{n}')


# Backward-compatible aliases kept so existing tests continue to work.
CreatorUserFactory = AnalystUserFactory
RespondentUserFactory = ViewerUserFactory

class SurveyFactory(DjangoModelFactory):
    class Meta:
        model = Survey

    title = factory.Sequence(lambda n: f'Survey {n}')
    description = 'A test survey.'
    created_by = factory.SubFactory(CreatorUserFactory)
    is_active = True
    version = 1


class SectionFactory(DjangoModelFactory):
    class Meta:
        model = Section

    survey = factory.SubFactory(SurveyFactory)
    title = factory.Sequence(lambda n: f'Section {n}')
    description = ''
    order = factory.Sequence(lambda n: n)
    is_visible = True
    condition = {}


class FieldFactory(DjangoModelFactory):
    class Meta:
        model = Field

    section = factory.SubFactory(SectionFactory)
    label = factory.Sequence(lambda n: f'Field {n}')
    field_type = Field.FieldType.TEXT
    is_required = False
    is_encrypted = False
    order = factory.Sequence(lambda n: n)
    placeholder = ''
    help_text = ''
    condition = {}

    class Params:
        required = factory.Trait(is_required=True)
        encrypted = factory.Trait(is_encrypted=True)
        number = factory.Trait(field_type=Field.FieldType.NUMBER)
        radio = factory.Trait(field_type=Field.FieldType.RADIO)
        checkbox = factory.Trait(field_type=Field.FieldType.CHECKBOX)
        dropdown = factory.Trait(field_type=Field.FieldType.DROPDOWN)
        rating = factory.Trait(field_type=Field.FieldType.RATING)
        scale = factory.Trait(field_type=Field.FieldType.SCALE)
        date = factory.Trait(field_type=Field.FieldType.DATE)
        email_type = factory.Trait(field_type=Field.FieldType.EMAIL)


class FieldOptionFactory(DjangoModelFactory):
    class Meta:
        model = FieldOption

    field = factory.SubFactory(FieldFactory, radio=True)
    label = factory.Sequence(lambda n: f'Option {n}')
    value = factory.Sequence(lambda n: f'option_{n}')
    order = factory.Sequence(lambda n: n)


class ConditionalLogicFactory(DjangoModelFactory):
    class Meta:
        model = ConditionalLogic

    trigger_field = factory.SubFactory(FieldFactory)
    operator = ConditionalLogic.Operator.EQUALS
    value = 'yes'
    target_field = factory.SubFactory(FieldFactory)
    target_section = None
    action = ConditionalLogic.Action.SHOW


class FieldDependencyFactory(DjangoModelFactory):
    class Meta:
        model = FieldDependency

    source_field = factory.SubFactory(FieldFactory)
    target_field = factory.SubFactory(FieldFactory)
    dep_type = FieldDependency.DepType.PREFILL
    rule = {}

class SurveyResponseFactory(DjangoModelFactory):
    class Meta:
        model = SurveyResponse

    survey = factory.SubFactory(SurveyFactory)
    respondent = None
    status = SurveyResponse.Status.IN_PROGRESS
    session_token = factory.LazyFunction(lambda: secrets.token_urlsafe(32))
    ip_address = '127.0.0.1'

    class Params:
        draft = factory.Trait(status=SurveyResponse.Status.DRAFT)
        completed = factory.Trait(status=SurveyResponse.Status.COMPLETED)
        abandoned = factory.Trait(status=SurveyResponse.Status.ABANDONED)


class AnswerFactory(DjangoModelFactory):
    class Meta:
        model = Answer

    response = factory.SubFactory(SurveyResponseFactory)
    field = factory.SubFactory(FieldFactory)
    value_text = 'sample answer'
    value_number = None
    value_date = None
    value_choices = None
    is_encrypted = False


class AuditLogFactory(DjangoModelFactory):
    class Meta:
        model = AuditLog

    user = factory.SubFactory(UserFactory)
    action = 'create'
    model_name = 'Survey'
    object_id = factory.Sequence(lambda n: str(n))
    changes = {}

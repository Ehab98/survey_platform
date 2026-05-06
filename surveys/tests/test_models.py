import secrets
from django.db import IntegrityError
from django.test import TestCase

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

from .factories import (
    AdminUserFactory,
    AnswerFactory,
    AuditLogFactory,
    CreatorUserFactory,
    FieldDependencyFactory,
    FieldFactory,
    FieldOptionFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
    UserFactory,
)


class TestSurveyModel(TestCase):
    def test_create_survey(self):
        creator = CreatorUserFactory()
        survey = SurveyFactory(created_by=creator, title='Customer Feedback')
        self.assertEqual(survey.title, 'Customer Feedback')
        self.assertTrue(survey.is_active)
        self.assertEqual(survey.version, 1)
        self.assertEqual(survey.created_by, creator)

    def test_str_representation(self):
        survey = SurveyFactory(title='NPS Survey')
        self.assertEqual(str(survey), 'NPS Survey')

    def test_default_ordering_newest_first(self):
        s1 = SurveyFactory(title='First')
        s2 = SurveyFactory(title='Second')
        surveys = list(Survey.objects.all())
        self.assertEqual(surveys[0], s2)
        self.assertEqual(surveys[1], s1)

    def test_created_by_set_null_on_user_delete(self):
        creator = CreatorUserFactory()
        survey = SurveyFactory(created_by=creator)
        creator.delete()
        survey.refresh_from_db()
        self.assertIsNone(survey.created_by)

    def test_cascade_delete_sections(self):
        survey = SurveyFactory()
        SectionFactory(survey=survey)
        SectionFactory(survey=survey)
        survey.delete()
        self.assertEqual(Section.objects.count(), 0)


class TestSectionModel(TestCase):
    def test_create_section(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey, title='Demographics', order=1)
        self.assertEqual(section.title, 'Demographics')
        self.assertEqual(section.survey, survey)
        self.assertTrue(section.is_visible)

    def test_str_representation(self):
        section = SectionFactory(title='About You')
        self.assertIn('About You', str(section))

    def test_ordering_by_order_field(self):
        survey = SurveyFactory()
        s2 = SectionFactory(survey=survey, order=2)
        s1 = SectionFactory(survey=survey, order=1)
        sections = list(survey.sections.all())
        self.assertEqual(sections[0], s1)
        self.assertEqual(sections[1], s2)

    def test_condition_defaults_to_empty_dict(self):
        section = SectionFactory()
        self.assertEqual(section.condition, {})

    def test_cascade_delete_fields(self):
        section = SectionFactory()
        FieldFactory(section=section)
        section.delete()
        self.assertEqual(Field.objects.count(), 0)


class TestFieldModel(TestCase):
    def test_create_text_field(self):
        field = FieldFactory(field_type=Field.FieldType.TEXT, label='Full Name')
        self.assertEqual(field.field_type, 'text')
        self.assertEqual(field.label, 'Full Name')
        self.assertFalse(field.is_required)
        self.assertFalse(field.is_encrypted)

    def test_all_field_types_are_valid(self):
        section = SectionFactory()
        for ft in Field.FieldType.values:
            f = FieldFactory(section=section, field_type=ft, order=0)
            self.assertEqual(f.field_type, ft)

    def test_required_field_flag(self):
        field = FieldFactory(is_required=True)
        self.assertTrue(field.is_required)

    def test_encryption_flag(self):
        field = FieldFactory(is_encrypted=True)
        self.assertTrue(field.is_encrypted)

    def test_str_representation(self):
        field = FieldFactory(label='Email Address')
        self.assertIn('Email Address', str(field))

    def test_ordering_by_order_field(self):
        section = SectionFactory()
        f2 = FieldFactory(section=section, order=2)
        f1 = FieldFactory(section=section, order=1)
        fields = list(section.fields.all())
        self.assertEqual(fields[0], f1)
        self.assertEqual(fields[1], f2)


class TestFieldOptionModel(TestCase):
    def test_create_option(self):
        field = FieldFactory(field_type=Field.FieldType.RADIO)
        opt = FieldOptionFactory(field=field, label='Yes', value='yes', order=0)
        self.assertEqual(opt.label, 'Yes')
        self.assertEqual(opt.value, 'yes')

    def test_str_representation(self):
        opt = FieldOptionFactory(label='Option A')
        self.assertIn('Option A', str(opt))

    def test_cascade_delete_on_field_delete(self):
        field = FieldFactory(field_type=Field.FieldType.RADIO)
        FieldOptionFactory(field=field)
        field.delete()
        self.assertEqual(FieldOption.objects.count(), 0)


class TestConditionalLogicModel(TestCase):
    def test_create_conditional_logic(self):
        section = SectionFactory()
        trigger = FieldFactory(section=section)
        target = FieldFactory(section=section)
        logic = ConditionalLogic.objects.create(
            trigger_field=trigger,
            operator=ConditionalLogic.Operator.EQUALS,
            value='yes',
            target_field=target,
            action=ConditionalLogic.Action.SHOW,
        )
        self.assertEqual(logic.operator, 'equals')
        self.assertEqual(logic.action, 'show')

    def test_str_representation(self):
        section = SectionFactory()
        trigger = FieldFactory(section=section, label='Trigger')
        target = FieldFactory(section=section)
        logic = ConditionalLogic.objects.create(
            trigger_field=trigger,
            operator=ConditionalLogic.Operator.EQUALS,
            value='yes',
            target_field=target,
            action=ConditionalLogic.Action.SHOW,
        )
        self.assertIn('Trigger', str(logic))

    def test_target_section_instead_of_field(self):
        section = SectionFactory()
        trigger = FieldFactory(section=section)
        target_section = SectionFactory(survey=section.survey)
        logic = ConditionalLogic.objects.create(
            trigger_field=trigger,
            operator=ConditionalLogic.Operator.EQUALS,
            value='yes',
            target_section=target_section,
            action=ConditionalLogic.Action.SKIP_TO,
        )
        self.assertIsNone(logic.target_field)
        self.assertEqual(logic.target_section, target_section)


class TestFieldDependencyModel(TestCase):
    def test_create_prefill_dependency(self):
        section = SectionFactory()
        source = FieldFactory(section=section)
        target = FieldFactory(section=section)
        dep = FieldDependencyFactory(source_field=source, target_field=target)
        self.assertEqual(dep.dep_type, 'prefill')

    def test_str_representation(self):
        dep = FieldDependencyFactory()
        text = str(dep)
        self.assertIn('→', text)


class TestSurveyResponseModel(TestCase):
    def test_create_response(self):
        survey = SurveyFactory()
        token = secrets.token_urlsafe(32)
        resp = SurveyResponse.objects.create(
            survey=survey,
            session_token=token,
            status=SurveyResponse.Status.IN_PROGRESS,
        )
        self.assertEqual(resp.status, 'in_progress')
        self.assertIsNotNone(resp.started_at)

    def test_session_token_uniqueness(self):
        survey = SurveyFactory()
        token = secrets.token_urlsafe(32)
        SurveyResponseFactory(survey=survey, session_token=token)
        with self.assertRaises(IntegrityError):
            SurveyResponseFactory(survey=survey, session_token=token)

    def test_str_representation(self):
        resp = SurveyResponseFactory()
        self.assertIn(resp.survey.title, str(resp))

    def test_default_ordering_newest_first(self):
        survey = SurveyFactory()
        r1 = SurveyResponseFactory(survey=survey)
        r2 = SurveyResponseFactory(survey=survey)
        responses = list(SurveyResponse.objects.filter(survey=survey))
        self.assertEqual(responses[0], r2)

    def test_completed_at_nullable(self):
        resp = SurveyResponseFactory()
        self.assertIsNone(resp.completed_at)


class TestAnswerModel(TestCase):
    def test_create_text_answer(self):
        response = SurveyResponseFactory()
        field = FieldFactory(section__survey=response.survey)
        answer = Answer.objects.create(
            response=response,
            field=field,
            value_text='Hello',
        )
        self.assertEqual(answer.value_text, 'Hello')
        self.assertFalse(answer.is_encrypted)

    def test_unique_together_response_field(self):
        response = SurveyResponseFactory()
        field = FieldFactory(section__survey=response.survey)
        Answer.objects.create(response=response, field=field, value_text='first')
        with self.assertRaises(IntegrityError):
            Answer.objects.create(response=response, field=field, value_text='second')

    def test_encrypted_flag(self):
        field = FieldFactory(is_encrypted=True)
        answer = Answer.objects.create(
            response=SurveyResponseFactory(survey=field.section.survey),
            field=field,
            encrypted_value='tok',
            is_encrypted=True,
        )
        self.assertTrue(answer.is_encrypted)

    def test_str_representation(self):
        answer = AnswerFactory()
        self.assertIn(answer.field.label, str(answer))


class TestAuditLogModel(TestCase):
    def test_create_audit_log(self):
        user = UserFactory()
        log = AuditLogFactory(user=user, action='create', model_name='Survey')
        self.assertEqual(log.action, 'create')
        self.assertEqual(log.model_name, 'Survey')

    def test_audit_log_created_on_survey_save(self):
        before = AuditLog.objects.count()
        SurveyFactory()
        after = AuditLog.objects.count()
        self.assertGreater(after, before)

    def test_audit_log_created_on_survey_update(self):
        survey = SurveyFactory()
        before = AuditLog.objects.count()
        survey.title = 'Updated Title'
        survey.save()
        after = AuditLog.objects.count()
        self.assertEqual(after, before + 1)

    def test_audit_log_created_on_survey_delete(self):
        survey = SurveyFactory()
        before = AuditLog.objects.count()
        survey.delete()
        after = AuditLog.objects.count()
        self.assertEqual(after, before + 1)
        last_log = AuditLog.objects.order_by('-timestamp').first()
        self.assertEqual(last_log.action, 'delete')

    def test_audit_log_ordering_newest_first(self):
        log1 = AuditLogFactory()
        log2 = AuditLogFactory()
        logs = list(AuditLog.objects.all())
        self.assertEqual(logs[0], log2)

from django.test import TestCase

from surveys.models import Answer, Field, SurveyResponse
from surveys.serializers import SurveyResponseSerializer
from surveys.serializers.field import (
    ConditionalLogicSerializer,
    FieldDependencySerializer,
    FieldSerializer,
)
from surveys.serializers.response import AnswerSerializer

from .factories import (
    CreatorUserFactory,
    FieldFactory,
    FieldOptionFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
)


class TestAnswerSerializerValueRouting(TestCase):

    def _serialize(self, field, value):
        data = {'field': field.id, 'value': value}
        s = AnswerSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        return s.validated_data

    def test_text_field_stored_as_value_text(self):
        field = FieldFactory(field_type=Field.FieldType.TEXT)
        result = self._serialize(field, 'hello')
        self.assertEqual(result['value_text'], 'hello')
        self.assertNotIn('value_number', result)

    def test_number_field_stored_as_value_number(self):
        field = FieldFactory(field_type=Field.FieldType.NUMBER)
        result = self._serialize(field, 42)
        self.assertAlmostEqual(result['value_number'], 42.0)

    def test_rating_field_stored_as_value_number(self):
        field = FieldFactory(field_type=Field.FieldType.RATING)
        result = self._serialize(field, 4)
        self.assertAlmostEqual(result['value_number'], 4.0)

    def test_scale_field_stored_as_value_number(self):
        field = FieldFactory(field_type=Field.FieldType.SCALE)
        result = self._serialize(field, 7)
        self.assertAlmostEqual(result['value_number'], 7.0)

    def test_date_field_stored_as_value_date(self):
        field = FieldFactory(field_type=Field.FieldType.DATE)
        result = self._serialize(field, '2025-01-15')
        self.assertEqual(str(result['value_date']), '2025-01-15')

    def test_checkbox_field_stored_as_value_choices(self):
        field = FieldFactory(field_type=Field.FieldType.CHECKBOX)
        result = self._serialize(field, ['a', 'b'])
        self.assertEqual(result['value_choices'], ['a', 'b'])

    def test_checkbox_rejects_non_list(self):
        field = FieldFactory(field_type=Field.FieldType.CHECKBOX)
        data = {'field': field.id, 'value': 'not-a-list'}
        s = AnswerSerializer(data=data)
        self.assertFalse(s.is_valid())
        self.assertIn('value', s.errors)

    def test_number_field_rejects_non_numeric(self):
        field = FieldFactory(field_type=Field.FieldType.NUMBER)
        data = {'field': field.id, 'value': 'not-a-number'}
        s = AnswerSerializer(data=data)
        self.assertFalse(s.is_valid())
        self.assertIn('value', s.errors)

    def test_radio_field_stored_as_value_text(self):
        field = FieldFactory(field_type=Field.FieldType.RADIO)
        result = self._serialize(field, 'option_a')
        self.assertEqual(result['value_text'], 'option_a')

    def test_email_field_stored_as_value_text(self):
        field = FieldFactory(field_type=Field.FieldType.EMAIL)
        result = self._serialize(field, 'test@example.com')
        self.assertEqual(result['value_text'], 'test@example.com')


class TestAnswerSerializerEncryption(TestCase):

    def test_encrypted_field_stores_encrypted_value(self):
        field = FieldFactory(is_encrypted=True, field_type=Field.FieldType.TEXT)
        data = {'field': field.id, 'value': 'secret123'}
        s = AnswerSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        vd = s.validated_data
        self.assertTrue(vd.get('is_encrypted'))
        self.assertIn('encrypted_value', vd)
        self.assertNotEqual(vd['encrypted_value'], 'secret123')

    def test_encrypted_answer_masked_in_representation(self):
        field = FieldFactory(is_encrypted=True)
        response = SurveyResponseFactory(survey=field.section.survey)
        answer = Answer.objects.create(
            response=response,
            field=field,
            encrypted_value='sometoken',
            is_encrypted=True,
        )
        s = AnswerSerializer(answer)
        data = s.data
        self.assertEqual(data['value_text'], '***')
        self.assertIsNone(data['value_number'])
        self.assertIsNone(data['value_date'])
        self.assertIsNone(data['value_choices'])

    def test_plaintext_answer_not_masked(self):
        field = FieldFactory(is_encrypted=False)
        response = SurveyResponseFactory(survey=field.section.survey)
        answer = Answer.objects.create(
            response=response, field=field, value_text='open text'
        )
        s = AnswerSerializer(answer)
        self.assertEqual(s.data['value_text'], 'open text')


class TestSurveyResponseSerializerSessionToken(TestCase):
    def test_auto_generates_session_token_when_missing(self):
        survey = SurveyFactory()
        data = {'survey': str(survey.id), 'status': 'in_progress'}
        s = SurveyResponseSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        self.assertIn('session_token', s.validated_data)
        self.assertTrue(len(s.validated_data['session_token']) > 10)

    def test_preserves_provided_session_token(self):
        survey = SurveyFactory()
        token = 'my-custom-token-abc123'
        data = {'survey': str(survey.id), 'status': 'in_progress', 'session_token': token}
        s = SurveyResponseSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        self.assertEqual(s.validated_data['session_token'], token)


class TestSurveyResponseSerializerCompletionValidation(TestCase):
    def test_completing_with_all_required_fields_answered(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        data = {
            'status': 'completed',
            'answers': [{'field': field.id, 'value': 'answered'}],
        }
        s = SurveyResponseSerializer(response, data=data, partial=True)
        self.assertTrue(s.is_valid(), s.errors)

    def test_completing_with_missing_required_field_raises(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        data = {'status': 'completed', 'answers': []}
        s = SurveyResponseSerializer(response, data=data, partial=True)
        self.assertFalse(s.is_valid())

    def test_completing_with_existing_db_answers_counts(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        Answer.objects.create(response=response, field=field, value_text='db answer')
        data = {'status': 'completed', 'answers': []}
        s = SurveyResponseSerializer(response, data=data, partial=True)
        self.assertTrue(s.is_valid(), s.errors)

    def test_create_saves_nested_answers(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section)
        data = {
            'survey': str(survey.id),
            'status': 'in_progress',
            'answers': [{'field': field.id, 'value': 'test'}],
        }
        s = SurveyResponseSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)
        instance = s.save()
        self.assertEqual(instance.answers.count(), 1)

    def test_update_upserts_existing_answers(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section)
        response = SurveyResponseFactory(survey=survey)
        Answer.objects.create(response=response, field=field, value_text='old')
        data = {'answers': [{'field': field.id, 'value': 'updated'}]}
        s = SurveyResponseSerializer(response, data=data, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        s.save()
        answer = response.answers.get(field=field)
        self.assertEqual(answer.value_text, 'updated')


class TestConditionalLogicSerializer(TestCase):
    def _make_data(self, **kwargs):
        section = SectionFactory()
        trigger = FieldFactory(section=section)
        target = FieldFactory(section=section)
        return {
            'trigger_field': trigger.id,
            'operator': 'equals',
            'value': 'yes',
            'target_field': target.id,
            'action': 'show',
            **kwargs,
        }

    def test_valid_logic_with_target_field(self):
        s = ConditionalLogicSerializer(data=self._make_data())
        self.assertTrue(s.is_valid(), s.errors)

    def test_valid_logic_with_target_section(self):
        section = SectionFactory()
        trigger = FieldFactory(section=section)
        target_section = SectionFactory(survey=section.survey)
        data = {
            'trigger_field': trigger.id,
            'operator': 'equals',
            'value': 'yes',
            'target_section': target_section.id,
            'action': 'skip_to',
        }
        s = ConditionalLogicSerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)

    def test_requires_target_field_or_section(self):
        section = SectionFactory()
        trigger = FieldFactory(section=section)
        data = {
            'trigger_field': trigger.id,
            'operator': 'equals',
            'value': 'yes',
            'action': 'show',
        }
        s = ConditionalLogicSerializer(data=data)
        self.assertFalse(s.is_valid())

    def test_invalid_operator_rejected(self):
        data = self._make_data(operator='invalid_op')
        s = ConditionalLogicSerializer(data=data)
        self.assertFalse(s.is_valid())
        self.assertIn('operator', s.errors)

    def test_invalid_action_rejected(self):
        data = self._make_data(action='fly')
        s = ConditionalLogicSerializer(data=data)
        self.assertFalse(s.is_valid())
        self.assertIn('action', s.errors)


class TestFieldDependencySerializer(TestCase):
    def test_valid_dependency(self):
        section = SectionFactory()
        source = FieldFactory(section=section)
        target = FieldFactory(section=section)
        data = {'source_field': source.id, 'target_field': target.id, 'dep_type': 'prefill', 'rule': {}}
        s = FieldDependencySerializer(data=data)
        self.assertTrue(s.is_valid(), s.errors)

    def test_same_field_rejected(self):
        field = FieldFactory()
        data = {'source_field': field.id, 'target_field': field.id, 'dep_type': 'prefill', 'rule': {}}
        s = FieldDependencySerializer(data=data)
        self.assertFalse(s.is_valid())

    def test_cross_survey_fields_rejected(self):
        source = FieldFactory()
        target = FieldFactory()
        data = {'source_field': source.id, 'target_field': target.id, 'dep_type': 'calculate', 'rule': {}}
        s = FieldDependencySerializer(data=data)
        self.assertFalse(s.is_valid())


class TestFieldSerializerNestedContext(TestCase):
    def test_section_hidden_when_nested_in_section_context(self):
        field = FieldFactory()
        s = FieldSerializer(field, context={'_nested_in_section': True})
        self.assertNotIn('section', s.data)

    def test_section_present_when_not_nested(self):
        field = FieldFactory()
        s = FieldSerializer(field)
        self.assertIn('section', s.data)

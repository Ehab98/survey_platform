from django.test import TestCase
from rest_framework.exceptions import ValidationError

from surveys.logic import (
    _build_answer_map,
    _eval_condition,
    _extract_value,
    evaluate_conditions,
    resolve_dependencies,
    validate_required_fields,
)
from surveys.models import Answer, Field, FieldDependency, FieldOption

from .factories import (
    FieldDependencyFactory,
    FieldFactory,
    FieldOptionFactory,
    SectionFactory,
    SurveyFactory,
    SurveyResponseFactory,
)

class TestExtractValue(TestCase):
    def _make_answer(self, **kwargs):
        """Build a minimal Answer-like dict for _extract_value."""
        base = {
            'value_choices': None,
            'value_number': None,
            'value_date': None,
            'value_text': None,
        }
        base.update(kwargs)
        return base

    def test_extracts_choices_first(self):
        d = self._make_answer(value_choices=['a', 'b'], value_text='x')
        self.assertEqual(_extract_value(d), ['a', 'b'])

    def test_extracts_number(self):
        d = self._make_answer(value_number=42.0)
        self.assertEqual(_extract_value(d), 42.0)

    def test_extracts_date(self):
        d = self._make_answer(value_date='2025-01-01')
        self.assertEqual(_extract_value(d), '2025-01-01')

    def test_extracts_text_as_fallback(self):
        d = self._make_answer(value_text='hello')
        self.assertEqual(_extract_value(d), 'hello')

    def test_returns_none_when_all_null(self):
        d = self._make_answer()
        self.assertIsNone(_extract_value(d))

    def test_model_instance_extraction(self):
        field = FieldFactory()
        response = SurveyResponseFactory(survey=field.section.survey)
        answer = Answer.objects.create(response=response, field=field, value_text='model val')
        self.assertEqual(_extract_value(answer, is_model=True), 'model val')

class TestEvalCondition(TestCase):
    def _cond(self, field_id, operator, value):
        return {'field_id': str(field_id), 'operator': operator, 'value': value}

    def test_eq_matches(self):
        answer_map = {'f1': 'yes'}
        self.assertTrue(_eval_condition(self._cond('f1', 'eq', 'yes'), answer_map))

    def test_eq_no_match(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'eq', 'no'), {'f1': 'yes'}))

    def test_neq_matches_different_value(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'neq', 'no'), {'f1': 'yes'}))

    def test_neq_fails_same_value(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'neq', 'yes'), {'f1': 'yes'}))

    def test_gt_numeric(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'gt', '5'), {'f1': 10}))
        self.assertFalse(_eval_condition(self._cond('f1', 'gt', '15'), {'f1': 10}))

    def test_lt_numeric(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'lt', '20'), {'f1': 10}))
        self.assertFalse(_eval_condition(self._cond('f1', 'lt', '5'), {'f1': 10}))

    def test_contains_substring(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'contains', 'ello'), {'f1': 'hello'}))

    def test_contains_case_insensitive(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'contains', 'ELLO'), {'f1': 'hello'}))

    def test_contains_no_match(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'contains', 'xyz'), {'f1': 'hello'}))

    def test_in_list(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'in', ['a', 'b', 'c']), {'f1': 'b'}))

    def test_in_no_match(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'in', ['a', 'b']), {'f1': 'z'}))

    def test_empty_condition_returns_true(self):
        self.assertTrue(_eval_condition({}, {'f1': 'anything'}))

    def test_missing_field_id_returns_true(self):
        self.assertTrue(_eval_condition({'operator': 'eq', 'value': 'yes'}, {}))

    def test_answer_not_in_map_returns_false(self):
        self.assertFalse(_eval_condition(self._cond('absent', 'eq', 'yes'), {}))

    def test_unknown_operator_returns_true(self):
        self.assertTrue(_eval_condition(self._cond('f1', 'unknown_op', 'yes'), {'f1': 'yes'}))

    def test_gt_non_numeric_returns_false(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'gt', '5'), {'f1': 'text'}))

    def test_lt_non_numeric_returns_false(self):
        self.assertFalse(_eval_condition(self._cond('f1', 'lt', '5'), {'f1': 'text'}))

class TestEvaluateConditions(TestCase):
    def test_visible_section_and_field_when_no_conditions(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey, condition={})
        field = FieldFactory(section=section, condition={})
        response = SurveyResponseFactory(survey=survey)

        visibility = evaluate_conditions(response, [])
        self.assertTrue(visibility[str(section.id)])
        self.assertTrue(visibility[str(field.id)])

    def test_hidden_section_hides_its_fields(self):
        survey = SurveyFactory()
        trigger_section = SectionFactory(survey=survey, condition={})
        trigger_field = FieldFactory(section=trigger_section, condition={})

        hidden_section = SectionFactory(
            survey=survey,
            condition={'field_id': str(trigger_field.id), 'operator': 'eq', 'value': 'yes'},
        )
        child_field = FieldFactory(section=hidden_section, condition={})

        response = SurveyResponseFactory(survey=survey)
        visibility = evaluate_conditions(response, [])
        self.assertFalse(visibility[str(hidden_section.id)])
        self.assertFalse(visibility[str(child_field.id)])

    def test_field_visible_when_condition_met(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey, condition={})
        trigger = FieldFactory(section=section, condition={})
        target = FieldFactory(
            section=section,
            condition={'field_id': str(trigger.id), 'operator': 'eq', 'value': 'yes'},
        )
        response = SurveyResponseFactory(survey=survey)
        incoming = [{'field': trigger, 'value_text': 'yes'}]
        visibility = evaluate_conditions(response, incoming)
        self.assertTrue(visibility[str(target.id)])

    def test_field_hidden_when_condition_not_met(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey, condition={})
        trigger = FieldFactory(section=section, condition={})
        target = FieldFactory(
            section=section,
            condition={'field_id': str(trigger.id), 'operator': 'eq', 'value': 'yes'},
        )
        response = SurveyResponseFactory(survey=survey)
        visibility = evaluate_conditions(response, [])
        self.assertFalse(visibility[str(target.id)])

    def test_db_answers_used_in_evaluation(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey, condition={})
        trigger = FieldFactory(section=section, condition={})
        target = FieldFactory(
            section=section,
            condition={'field_id': str(trigger.id), 'operator': 'eq', 'value': 'yes'},
        )
        response = SurveyResponseFactory(survey=survey)
        Answer.objects.create(response=response, field=trigger, value_text='yes')
        visibility = evaluate_conditions(response, [])
        self.assertTrue(visibility[str(target.id)])

class TestResolveDependencies(TestCase):
    def test_prefill_resolves_matching_option(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        source_field = FieldFactory(section=section)
        target_field = FieldFactory(section=section, field_type=Field.FieldType.RADIO)
        opt_a = FieldOptionFactory(field=target_field, label='Cat A', value='cat_a')
        opt_b = FieldOptionFactory(field=target_field, label='Cat B', value='cat_b')

        FieldDependency.objects.create(
            source_field=source_field,
            target_field=target_field,
            dep_type=FieldDependency.DepType.PREFILL,
            rule={'match_field': 'value'},
        )
        response = SurveyResponseFactory(survey=survey)
        incoming = [{'field': source_field, 'value_text': 'cat_a'}]
        resolved = resolve_dependencies(response, incoming)

        target_key = str(target_field.id)
        self.assertIn(target_key, resolved)
        self.assertIn(str(opt_a.id), resolved[target_key])
        self.assertNotIn(str(opt_b.id), resolved[target_key])

    def test_no_match_returns_empty_list(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        source_field = FieldFactory(section=section)
        target_field = FieldFactory(section=section, field_type=Field.FieldType.RADIO)
        FieldOptionFactory(field=target_field, value='opt_x')
        FieldDependency.objects.create(
            source_field=source_field,
            target_field=target_field,
            dep_type=FieldDependency.DepType.PREFILL,
            rule={'match_field': 'value'},
        )
        response = SurveyResponseFactory(survey=survey)
        incoming = [{'field': source_field, 'value_text': 'no_match'}]
        resolved = resolve_dependencies(response, incoming)
        self.assertEqual(resolved.get(str(target_field.id), []), [])

    def test_unanswered_source_not_resolved(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        source = FieldFactory(section=section)
        target = FieldFactory(section=section, field_type=Field.FieldType.RADIO)
        FieldOptionFactory(field=target, value='x')
        FieldDependency.objects.create(
            source_field=source, target_field=target,
            dep_type=FieldDependency.DepType.PREFILL, rule={'match_field': 'value'},
        )
        response = SurveyResponseFactory(survey=survey)
        resolved = resolve_dependencies(response, [])
        self.assertNotIn(str(target.id), resolved)

class TestValidateRequiredFields(TestCase):
    def test_passes_when_all_required_answered(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        visibility = {str(section.id): True, str(field.id): True}
        incoming = [{'field': field, 'value_text': 'answer'}]
        validate_required_fields(response, incoming, visibility)

    def test_raises_when_required_field_missing(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=True, label='Email')
        response = SurveyResponseFactory(survey=survey)
        visibility = {str(section.id): True, str(field.id): True}
        with self.assertRaises(ValidationError) as ctx:
            validate_required_fields(response, [], visibility)
        self.assertIn('Email', str(ctx.exception.detail))

    def test_skips_hidden_required_fields(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        hidden_field = FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        visibility = {str(section.id): True, str(hidden_field.id): False}
        validate_required_fields(response, [], visibility)

    def test_existing_db_answers_satisfy_requirement(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=True)
        response = SurveyResponseFactory(survey=survey)
        Answer.objects.create(response=response, field=field, value_text='existing')
        visibility = {str(section.id): True, str(field.id): True}
        validate_required_fields(response, [], visibility)

    def test_multiple_missing_fields_all_reported(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        f1 = FieldFactory(section=section, is_required=True, label='Name')
        f2 = FieldFactory(section=section, is_required=True, label='Email')
        response = SurveyResponseFactory(survey=survey)
        visibility = {
            str(section.id): True,
            str(f1.id): True,
            str(f2.id): True,
        }
        with self.assertRaises(ValidationError) as ctx:
            validate_required_fields(response, [], visibility)
        detail = str(ctx.exception.detail)
        self.assertIn('Name', detail)
        self.assertIn('Email', detail)

    def test_optional_fields_not_enforced(self):
        survey = SurveyFactory()
        section = SectionFactory(survey=survey)
        field = FieldFactory(section=section, is_required=False)
        response = SurveyResponseFactory(survey=survey)
        visibility = {str(section.id): True, str(field.id): True}
        validate_required_fields(response, [], visibility)
